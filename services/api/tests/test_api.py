from collections.abc import AsyncIterator

import fakeredis.aioredis
import httpx
import pytest

from app.config import Settings
from app.main import create_app


def make_recommendation_event() -> dict[str, object]:
    return {
        "event": "trade.recommendation.v1",
        "source": "tradingagents",
        "payload": {
            "symbol": "XAUUSD",
            "direction": "LONG",
            "confidence": 0.92,
            "entry": "3345.20",
            "stop_loss": "3336.10",
            "take_profit": "3368.50",
            "reasoning": ["EMA crossover"],
        },
    }


async def make_client(dev_ingest: bool = True) -> httpx.AsyncClient:
    settings = Settings(redis_url="redis://test/0", dev_ingest=dev_ingest)
    app = create_app(settings)
    app.state.bus._redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with await make_client() as c:
        yield c


async def test_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "api"


async def test_publish_then_recent(client: httpx.AsyncClient) -> None:
    posted = await client.post("/v1/events", json=make_recommendation_event())
    assert posted.status_code == 202, posted.text

    response = await client.get("/v1/events/recent")
    assert response.status_code == 200
    events = response.json()
    assert len(events) == 1
    assert events[0]["event"] == "trade.recommendation.v1"
    assert events[0]["payload"]["symbol"] == "XAUUSD"


async def test_publish_rejected_when_dev_ingest_off() -> None:
    async with await make_client(dev_ingest=False) as client:
        response = await client.post("/v1/events", json=make_recommendation_event())
        assert response.status_code == 403


async def test_invalid_envelope_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post("/v1/events", json={"event": "nope", "payload": {}})
    assert response.status_code == 422


async def test_invalid_payload_rejected(client: httpx.AsyncClient) -> None:
    event = make_recommendation_event()
    event["payload"] = {"symbol": "XAUUSD"}
    response = await client.post("/v1/events", json=event)
    assert response.status_code == 422
