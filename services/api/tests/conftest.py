from collections.abc import AsyncIterator
from pathlib import Path

import fakeredis.aioredis
import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db import init_db, make_session_factory
from app.main import create_app
from app.ratelimit import RateLimiter


@pytest.fixture
async def client(tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    """A fully wired app on sqlite + fakeredis, dev ingest on, http cookies."""
    settings = Settings(
        redis_url="redis://test/0",
        database_url="sqlite+aiosqlite://",
        secrets_dir=tmp_path / "secrets",
        dev_ingest=True,
        secure_cookies=False,
    )
    app = create_app(settings)
    # Replace redis-backed pieces with an in-memory fake and a shared engine
    # (sqlite in-memory needs a single connection kept alive for the test).
    app.state.bus._redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    app.state.limiter = RateLimiter(app.state.bus.redis)
    # StaticPool: one shared connection so the in-memory DB survives across
    # requests within a test.
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    await init_db(engine)
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        # Engine is initialized above; ASGITransport does not run lifespan.
        yield c
    await engine.dispose()
    await app.state.bus.close()


async def bootstrap_owner(
    client: httpx.AsyncClient, email: str = "owner@example.com", password: str = "correct-horse-1"
) -> str:
    resp = await client.post("/v1/auth/bootstrap", json={"email": email, "password": password})
    assert resp.status_code == 201, resp.text
    return str(resp.json()["access_token"])


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
