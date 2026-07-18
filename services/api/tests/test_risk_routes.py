import httpx

from tests.conftest import auth_header, bootstrap_owner


async def test_kill_switch_requires_auth(client: httpx.AsyncClient) -> None:
    assert (await client.get("/v1/risk/kill-switch")).status_code == 401


async def test_kill_switch_engage_requires_fresh_mfa(client: httpx.AsyncClient) -> None:
    # Bootstrap token has mfa_fresh=False (no MFA at bootstrap), so engaging is
    # blocked until a fresh MFA login.
    token = await bootstrap_owner(client)
    resp = await client.post("/v1/risk/kill-switch", headers=auth_header(token))
    assert resp.status_code == 401
    assert "MFA" in resp.json()["detail"]

    # Reading status is allowed for any authenticated user.
    status = await client.get("/v1/risk/kill-switch", headers=auth_header(token))
    assert status.status_code == 200
    assert status.json()["engaged"] is False
