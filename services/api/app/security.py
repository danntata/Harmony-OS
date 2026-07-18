"""Security primitives: Argon2id hashing, JWT, refresh tokens, lockout, TOTP."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from pydantic import BaseModel

from app.models import Role

ACCESS_TOKEN_TTL_SECONDS = 900  # spec: ≤ 15 min
REFRESH_TOKEN_TTL_DAYS = 7
JWT_ISSUER = "harmony"
_ALGORITHM = "HS256"

_hasher = PasswordHasher()  # argon2id by default


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


class AccessClaims(BaseModel):
    sub: str
    role: Role
    mfa_fresh: bool


def create_access_token(
    user_id: str,
    role: Role,
    *,
    mfa_fresh: bool,
    secret: str,
    ttl_seconds: int = ACCESS_TOKEN_TTL_SECONDS,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "role": role.value,
        "mfa_fresh": mfa_fresh,
        "iss": JWT_ISSUER,
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
    }
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, secret: str) -> AccessClaims:
    """Raises jwt.InvalidTokenError on bad signature, expiry, or issuer."""
    payload = jwt.decode(
        token, secret, algorithms=[_ALGORITHM], issuer=JWT_ISSUER, options={"require": ["exp"]}
    )
    return AccessClaims(
        sub=payload["sub"], role=Role(payload["role"]), mfa_fresh=payload["mfa_fresh"]
    )


def new_refresh_token() -> tuple[str, str]:
    """Returns (raw token for the cookie, sha256 hash for storage)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


LOCKOUT_FREE_ATTEMPTS = 5
LOCKOUT_CAP_MINUTES = 60


def lockout_until(failed_logins: int, *, now: datetime | None = None) -> datetime | None:
    """Exponential backoff: 5 free attempts, then 1, 2, 4… minutes, capped at 60."""
    if failed_logins < LOCKOUT_FREE_ATTEMPTS:
        return None
    minutes = min(2 ** (failed_logins - LOCKOUT_FREE_ATTEMPTS), LOCKOUT_CAP_MINUTES)
    return (now or datetime.now(UTC)) + timedelta(minutes=minutes)


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="Harmony OS")


def verify_totp(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)
