import httpx

from tests.conftest import auth_header, bootstrap_owner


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


async def test_health_is_public(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "api"


async def test_publish_then_recent(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    posted = await client.post(
        "/v1/events", json=make_recommendation_event(), headers=auth_header(token)
    )
    assert posted.status_code == 202, posted.text

    response = await client.get("/v1/events/recent", headers=auth_header(token))
    assert response.status_code == 200
    events = response.json()
    assert len(events) == 1
    assert events[0]["event"] == "trade.recommendation.v1"
    assert events[0]["payload"]["symbol"] == "XAUUSD"


async def test_invalid_envelope_rejected(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    response = await client.post(
        "/v1/events", json={"event": "nope", "payload": {}}, headers=auth_header(token)
    )
    assert response.status_code == 422


async def test_invalid_payload_rejected(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    event = make_recommendation_event()
    event["payload"] = {"symbol": "XAUUSD"}
    response = await client.post("/v1/events", json=event, headers=auth_header(token))
    assert response.status_code == 422
