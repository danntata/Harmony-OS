from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pyotp
import pytest

from app.models import Role
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    lockout_until,
    new_refresh_token,
    new_totp_secret,
    verify_password,
    verify_totp,
)

SECRET = "0" * 64  # production secrets are 64 hex chars; keep tests above the HMAC floor


def test_password_hash_and_verify() -> None:
    digest = hash_password("correct horse battery staple")
    assert digest.startswith("$argon2id$")
    assert verify_password(digest, "correct horse battery staple")
    assert not verify_password(digest, "wrong")


def test_access_token_round_trip() -> None:
    token = create_access_token("user-1", Role.OWNER, mfa_fresh=True, secret=SECRET)
    claims = decode_access_token(token, SECRET)
    assert claims.sub == "user-1"
    assert claims.role is Role.OWNER
    assert claims.mfa_fresh is True


def test_expired_token_rejected() -> None:
    token = create_access_token(
        "user-1", Role.VIEWER, mfa_fresh=False, secret=SECRET, ttl_seconds=-10
    )
    with pytest.raises(pyjwt.ExpiredSignatureError):
        decode_access_token(token, SECRET)


def test_tampered_token_rejected() -> None:
    token = create_access_token("user-1", Role.VIEWER, mfa_fresh=False, secret=SECRET)
    with pytest.raises(pyjwt.InvalidTokenError):
        decode_access_token(token, "other-secret")


def test_refresh_token_hash_is_deterministic() -> None:
    raw, digest = new_refresh_token()
    assert hash_refresh_token(raw) == digest
    assert len(digest) == 64


def test_lockout_curve() -> None:
    now = datetime(2026, 7, 18, 12, 0, tzinfo=UTC)
    assert lockout_until(0, now=now) is None
    assert lockout_until(4, now=now) is None
    assert lockout_until(5, now=now) == now + timedelta(minutes=1)
    assert lockout_until(10, now=now) == now + timedelta(minutes=32)
    assert lockout_until(12, now=now) == now + timedelta(minutes=60)  # capped


def test_totp_round_trip() -> None:
    secret = new_totp_secret()
    code = pyotp.TOTP(secret).now()
    assert verify_totp(secret, code)
    assert not verify_totp(secret, "000000")
