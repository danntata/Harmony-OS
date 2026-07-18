import httpx

from tests.conftest import auth_header, bootstrap_owner

PW = "correct-horse-1"


async def test_bootstrap_once_then_conflict(client: httpx.AsyncClient) -> None:
    first = await client.post(
        "/v1/auth/bootstrap", json={"email": "owner@example.com", "password": PW}
    )
    assert first.status_code == 201
    assert "access_token" in first.json()
    assert "harmony_refresh" in first.cookies

    second = await client.post(
        "/v1/auth/bootstrap", json={"email": "other@example.com", "password": PW}
    )
    assert second.status_code == 409


async def test_bootstrap_rejects_short_password(client: httpx.AsyncClient) -> None:
    resp = await client.post(
        "/v1/auth/bootstrap", json={"email": "owner@example.com", "password": "short"}
    )
    assert resp.status_code == 422


async def test_login_sets_cookie_and_access_works(client: httpx.AsyncClient) -> None:
    await bootstrap_owner(client, password=PW)
    login = await client.post(
        "/v1/auth/login", json={"email": "owner@example.com", "password": PW}
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = await client.get("/v1/auth/me", headers=auth_header(token))
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"
    assert me.json()["role"] == "owner"


async def test_wrong_password_is_401(client: httpx.AsyncClient) -> None:
    await bootstrap_owner(client, password=PW)
    resp = await client.post(
        "/v1/auth/login", json={"email": "owner@example.com", "password": "nope"}
    )
    assert resp.status_code == 401


async def test_lockout_after_five_failures(client: httpx.AsyncClient) -> None:
    await bootstrap_owner(client, password=PW)
    for _ in range(5):
        await client.post("/v1/auth/login", json={"email": "owner@example.com", "password": "x"})
    # Even a correct password is now refused while locked.
    resp = await client.post(
        "/v1/auth/login", json={"email": "owner@example.com", "password": PW}
    )
    assert resp.status_code == 423


async def test_refresh_rotates_and_revokes_old(client: httpx.AsyncClient) -> None:
    await bootstrap_owner(client, password=PW)
    await client.post("/v1/auth/login", json={"email": "owner@example.com", "password": PW})
    original = client.cookies.get("harmony_refresh")
    assert original is not None

    # httpx keeps the cookie jar; refresh needs the CSRF header.
    first = await client.post("/v1/auth/refresh", headers={"X-Harmony-Csrf": "1"})
    assert first.status_code == 200
    rotated = client.cookies.get("harmony_refresh")
    assert rotated is not None and rotated != original  # rotated

    # Replay the real ORIGINAL (now rotated) token → theft signal, family revoked.
    client.cookies.clear()
    client.cookies.set("harmony_refresh", original, domain="test", path="/v1/auth")
    replay = await client.post("/v1/auth/refresh", headers={"X-Harmony-Csrf": "1"})
    assert replay.status_code == 401

    # The previously-legitimate rotated token is now dead too (family revoked).
    client.cookies.clear()
    client.cookies.set("harmony_refresh", rotated, domain="test", path="/v1/auth")
    dead = await client.post("/v1/auth/refresh", headers={"X-Harmony-Csrf": "1"})
    assert dead.status_code == 401


async def test_refresh_requires_csrf_header(client: httpx.AsyncClient) -> None:
    await bootstrap_owner(client, password=PW)
    await client.post("/v1/auth/login", json={"email": "owner@example.com", "password": PW})
    resp = await client.post("/v1/auth/refresh")
    assert resp.status_code == 403


async def test_logout_revokes_refresh(client: httpx.AsyncClient) -> None:
    await bootstrap_owner(client, password=PW)
    await client.post("/v1/auth/login", json={"email": "owner@example.com", "password": PW})
    out = await client.post("/v1/auth/logout")
    assert out.status_code == 204
    resp = await client.post("/v1/auth/refresh", headers={"X-Harmony-Csrf": "1"})
    assert resp.status_code == 401
