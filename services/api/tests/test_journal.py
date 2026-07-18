from uuid import uuid4

import httpx

from app.journal import record_execution
from harmony_core.events import EventEnvelope
from tests.conftest import auth_header, bootstrap_owner


def executed_envelope(order_id: str = "paper-1", symbol: str = "AAPL") -> EventEnvelope:
    return EventEnvelope(
        event="trade.executed.v1",
        source="broker-gateway",
        correlation_id=uuid4(),
        payload={
            "plan_event_id": str(uuid4()),
            "broker": "paper",
            "order_id": order_id,
            "status": "filled",
            "fill_price": "100.00",
            "mode": "demo",
            "symbol": symbol,
            "direction": "LONG",
        },
    )


async def test_journal_records_and_lists(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    factory = client._transport.app.state.session_factory  # type: ignore[attr-defined]

    await record_execution(factory, executed_envelope("paper-1", "AAPL"))
    await record_execution(factory, executed_envelope("paper-2", "BTC-USD"))

    resp = await client.get("/v1/journal", headers=auth_header(token))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 2
    assert {r["order_id"] for r in rows} == {"paper-1", "paper-2"}
    assert rows[0]["symbol"] in {"AAPL", "BTC-USD"}


async def test_journal_is_idempotent_on_event_id(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    factory = client._transport.app.state.session_factory  # type: ignore[attr-defined]

    env = executed_envelope("paper-9", "AAPL")
    await record_execution(factory, env)
    await record_execution(factory, env)  # replay — must not duplicate

    resp = await client.get("/v1/journal", headers=auth_header(token))
    assert len(resp.json()) == 1


async def test_journal_summary(client: httpx.AsyncClient) -> None:
    token = await bootstrap_owner(client)
    factory = client._transport.app.state.session_factory  # type: ignore[attr-defined]
    await record_execution(factory, executed_envelope("paper-1", "AAPL"))
    await record_execution(factory, executed_envelope("paper-2", "AAPL"))

    resp = await client.get("/v1/journal/summary", headers=auth_header(token))
    body = resp.json()
    assert body["total"] == 2
    assert body["filled"] == 2
    assert body["by_symbol"]["AAPL"] == 2
