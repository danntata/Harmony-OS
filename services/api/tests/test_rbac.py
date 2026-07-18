import httpx
from sqlalchemy import update

from app.models import Role, User
from tests.conftest import auth_header, bootstrap_owner


async def test_recent_requires_auth(client: httpx.AsyncClient) -> None:
    anon = await client.get("/v1/events/recent")
    assert anon.status_code == 401

    token = await bootstrap_owner(client)
    ok = await client.get("/v1/events/recent", headers=auth_header(token))
    assert ok.status_code == 200


async def test_publish_requires_owner_role(client: httpx.AsyncClient) -> None:
    await bootstrap_owner(client)
    # Demote the sole user to viewer to prove the role gate bites.
    async with client._transport.app.state.session_factory() as session:  # type: ignore[attr-defined]
        await session.execute(update(User).values(role=Role.VIEWER))
        await session.commit()

    # A fresh login now carries the viewer role in its token.
    login = await client.post(
        "/v1/auth/login", json={"email": "owner@example.com", "password": "correct-horse-1"}
    )
    viewer_token = login.json()["access_token"]

    resp = await client.post(
        "/v1/events",
        json={"event": "trade.plan.v1", "source": "x", "payload": {}},
        headers=auth_header(viewer_token),
    )
    assert resp.status_code == 403


async def test_invalid_token_rejected(client: httpx.AsyncClient) -> None:
    resp = await client.get("/v1/events/recent", headers=auth_header("garbage.token.here"))
    assert resp.status_code == 401
