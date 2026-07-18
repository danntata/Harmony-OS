import fakeredis.aioredis
import httpx
import pytest

from app.ratelimit import RateLimiter


@pytest.fixture
def limiter() -> RateLimiter:
    return RateLimiter(fakeredis.aioredis.FakeRedis(decode_responses=True))


async def test_allows_up_to_limit_then_blocks(limiter: RateLimiter) -> None:
    allowed = [await limiter.allow("k", limit=10, window_s=60) for _ in range(11)]
    assert allowed[:10] == [True] * 10
    assert allowed[10] is False


async def test_keys_are_independent(limiter: RateLimiter) -> None:
    for _ in range(10):
        assert await limiter.allow("a", limit=10, window_s=60)
    assert await limiter.allow("a", limit=10, window_s=60) is False
    assert await limiter.allow("b", limit=10, window_s=60) is True


async def test_login_endpoint_returns_429_after_limit(client: httpx.AsyncClient) -> None:
    # 10 login attempts per minute per IP; the 11th is throttled regardless of creds.
    last = None
    for _ in range(11):
        last = await client.post(
            "/v1/auth/login", json={"email": "nobody@example.com", "password": "x"}
        )
    assert last is not None
    assert last.status_code == 429
