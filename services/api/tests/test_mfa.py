import httpx
import pyotp

from tests.conftest import auth_header, bootstrap_owner

PW = "correct-horse-1"


async def test_mfa_setup_verify_then_login_demands_code(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client, password=PW)
    h = auth_header(token)

    setup = await client.post("/v1/auth/mfa/setup", headers=h)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")

    # Not enabled until a valid code is verified.
    verify = await client.post(
        "/v1/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()}, headers=h
    )
    assert verify.status_code == 204

    # Login now requires the code.
    no_code = await client.post(
        "/v1/auth/login", json={"email": "owner@example.com", "password": PW}
    )
    assert no_code.status_code == 401
    assert no_code.json()["detail"] == "mfa_required"

    with_code = await client.post(
        "/v1/auth/login",
        json={"email": "owner@example.com", "password": PW, "totp_code": pyotp.TOTP(secret).now()},
    )
    assert with_code.status_code == 200


async def test_mfa_verify_rejects_bad_code(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client, password=PW)
    h = auth_header(token)
    await client.post("/v1/auth/mfa/setup", headers=h)
    resp = await client.post("/v1/auth/mfa/verify", json={"code": "000000"}, headers=h)
    assert resp.status_code == 400
