"""Auth: bootstrap-only registration, login with lockout + MFA, rotating refresh."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, update

from app.audit import audit
from app.deps import SessionDep, UserDep, client_ip
from app.models import RefreshToken, Role, User
from app.security import (
    REFRESH_TOKEN_TTL_DAYS,
    create_access_token,
    hash_password,
    hash_refresh_token,
    lockout_until,
    new_refresh_token,
    new_totp_secret,
    totp_uri,
    verify_password,
    verify_totp,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])

REFRESH_COOKIE = "harmony_refresh"
CSRF_HEADER = "x-harmony-csrf"

# The pending (unverified) TOTP secret lives on the user row but mfa_enabled
# stays False until /mfa/verify proves the authenticator works.


class BootstrapRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    totp_code: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


async def _check_rate_limit(request: Request) -> None:
    limiter = request.app.state.limiter
    if not await limiter.allow(f"auth:{client_ip(request)}", limit=10, window_s=60):
        raise HTTPException(status_code=429, detail="too many requests")


# Path is "/" because Nginx serves the API under /api and strips the prefix
# before it reaches the app — a path-scoped cookie would never be sent back.
# Defense in depth still holds: httponly + Secure + SameSite=Strict, plus the
# CSRF header required on /refresh.
REFRESH_COOKIE_PATH = "/"


def _set_refresh_cookie(request: Request, response: Response, raw_token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        raw_token,
        max_age=REFRESH_TOKEN_TTL_DAYS * 86400,
        httponly=True,
        secure=request.app.state.settings.secure_cookies,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )


async def _issue_tokens(
    request: Request, response: Response, session: SessionDep, user: User, *, mfa_fresh: bool
) -> TokenResponse:
    raw, token_hash = new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_TTL_DAYS),
        )
    )
    _set_refresh_cookie(request, response, raw)
    access = create_access_token(
        user.id, user.role, mfa_fresh=mfa_fresh, secret=request.app.state.secrets.jwt_secret
    )
    return TokenResponse(access_token=access)


@router.post("/bootstrap", status_code=201)
async def bootstrap(
    body: BootstrapRequest, request: Request, response: Response, session: SessionDep
) -> TokenResponse:
    """Create the sole Owner account. Single-user system: works exactly once."""
    await _check_rate_limit(request)
    existing = (await session.execute(select(func.count()).select_from(User))).scalar_one()
    if existing:
        raise HTTPException(status_code=409, detail="already bootstrapped")
    user = User(
        email=body.email, password_hash=hash_password(body.password), role=Role.OWNER
    )
    session.add(user)
    await session.flush()
    await audit(
        session, actor=body.email, action="auth.bootstrap", ip=client_ip(request)
    )
    tokens = await _issue_tokens(request, response, session, user, mfa_fresh=False)
    await session.commit()
    return tokens


@router.post("/login")
async def login(
    body: LoginRequest, request: Request, response: Response, session: SessionDep
) -> TokenResponse:
    await _check_rate_limit(request)
    ip = client_ip(request)
    user = (
        await session.execute(select(User).where(User.email == body.email))
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if user is not None and user.locked_until is not None:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:  # sqlite loses tz
            locked_until = locked_until.replace(tzinfo=UTC)
        if locked_until > now:
            raise HTTPException(status_code=423, detail="account locked")

    if user is None or not verify_password(user.password_hash, body.password):
        if user is not None:
            user.failed_logins += 1
            user.locked_until = lockout_until(user.failed_logins, now=now)
            if user.locked_until is not None:
                await audit(session, actor=user.email, action="auth.lockout", ip=ip)
        await audit(session, actor=body.email, action="auth.login_failed", ip=ip)
        await session.commit()
        raise HTTPException(status_code=401, detail="invalid credentials")

    mfa_fresh = False
    if user.mfa_enabled:
        if user.totp_secret is None or not body.totp_code:
            raise HTTPException(status_code=401, detail="mfa_required")
        if not verify_totp(user.totp_secret, body.totp_code):
            await audit(session, actor=user.email, action="auth.mfa_failed", ip=ip)
            await session.commit()
            raise HTTPException(status_code=401, detail="mfa_required")
        mfa_fresh = True

    user.failed_logins = 0
    user.locked_until = None
    await audit(session, actor=user.email, action="auth.login", ip=ip)
    tokens = await _issue_tokens(request, response, session, user, mfa_fresh=mfa_fresh)
    await session.commit()
    return tokens


@router.post("/refresh")
async def refresh(request: Request, response: Response, session: SessionDep) -> TokenResponse:
    await _check_rate_limit(request)
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status_code=403, detail="missing csrf header")
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(status_code=401, detail="no refresh token")

    row = (
        await session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw))
        )
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if row is None:
        raise HTTPException(status_code=401, detail="invalid refresh token")

    if row.revoked_at is not None:
        # Reuse of a rotated token = possible theft: revoke the whole family.
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await audit(session, actor=row.user_id, action="auth.refresh_reuse_detected")
        await session.commit()
        raise HTTPException(status_code=401, detail="invalid refresh token")

    expires_at = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
    if expires_at < now:
        raise HTTPException(status_code=401, detail="refresh token expired")

    user = (await session.execute(select(User).where(User.id == row.user_id))).scalar_one()
    row.revoked_at = now
    await audit(session, actor=user.email, action="auth.refresh", ip=client_ip(request))
    tokens = await _issue_tokens(request, response, session, user, mfa_fresh=False)
    await session.commit()
    return tokens


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, session: SessionDep) -> None:
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == hash_refresh_token(raw))
            .values(revoked_at=datetime.now(UTC))
        )
        await session.commit()
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


class MeResponse(BaseModel):
    email: str
    role: Role
    mfa_enabled: bool


@router.get("/me")
async def me(user: UserDep, session: SessionDep) -> MeResponse:
    row = (await session.execute(select(User).where(User.id == user.sub))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=401, detail="unknown user")
    return MeResponse(email=row.email, role=row.role, mfa_enabled=row.mfa_enabled)


class MfaSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


@router.post("/mfa/setup")
async def mfa_setup(user: UserDep, session: SessionDep, request: Request) -> MfaSetupResponse:
    row = (await session.execute(select(User).where(User.id == user.sub))).scalar_one()
    secret = new_totp_secret()
    row.totp_secret = secret
    row.mfa_enabled = False  # pending until verified
    await audit(session, actor=row.email, action="auth.mfa_setup", ip=client_ip(request))
    await session.commit()
    return MfaSetupResponse(secret=secret, otpauth_uri=totp_uri(secret, row.email))


class MfaVerifyRequest(BaseModel):
    code: str


@router.post("/mfa/verify", status_code=204)
async def mfa_verify(
    body: MfaVerifyRequest, user: UserDep, session: SessionDep, request: Request
) -> None:
    row = (await session.execute(select(User).where(User.id == user.sub))).scalar_one()
    if row.totp_secret is None or not verify_totp(row.totp_secret, body.code):
        raise HTTPException(status_code=400, detail="invalid code")
    row.mfa_enabled = True
    await audit(session, actor=row.email, action="auth.mfa_enabled", ip=client_ip(request))
    await session.commit()
