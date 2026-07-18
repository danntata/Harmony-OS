from decimal import Decimal
from uuid import uuid4

from harmony_core.events import EventEnvelope
from broker_gateway.adapter import PaperBrokerAdapter
from broker_gateway.main import make_handler


def approved_envelope(with_snapshot: bool = True) -> EventEnvelope:
    payload: dict[str, object] = {
        "plan_event_id": str(uuid4()),
        "checks": {"kill_switch": "pass", "risk_per_trade": "pass"},
    }
    if with_snapshot:
        payload.update(
            {
                "symbol": "AAPL",
                "direction": "LONG",
                "position_size": "100",
                "entry": "100.00",
                "mode": "demo",
            }
        )
    return EventEnvelope(
        event="trade.approved.v1", source="harmony-risk", correlation_id=uuid4(), payload=payload
    )


async def test_handler_executes_and_emits_executed() -> None:
    handle = make_handler(PaperBrokerAdapter())
    env = approved_envelope()
    out = await handle(env)

    assert len(out) == 1
    ev = out[0]
    assert ev.event == "trade.executed.v1"
    assert ev.source == "broker-gateway"
    assert ev.payload["status"] == "filled"
    assert Decimal(ev.payload["fill_price"]) == Decimal("100.00")
    assert ev.payload["plan_event_id"] == env.payload["plan_event_id"]
    assert ev.payload["mode"] == "demo"


async def test_handler_skips_approval_without_order_snapshot() -> None:
    handle = make_handler(PaperBrokerAdapter())
    out = await handle(approved_envelope(with_snapshot=False))
    assert out == []
