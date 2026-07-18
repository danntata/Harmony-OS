from decimal import Decimal
from uuid import uuid4

from harmony_core.events import EventEnvelope
from vibetrading_adapter.engine import DemoPlanEngine
from vibetrading_adapter.main import make_handler


def recommendation_envelope(confidence: float = 0.8) -> EventEnvelope:
    return EventEnvelope(
        event="trade.recommendation.v1",
        source="tradingagents",
        correlation_id=uuid4(),
        payload={
            "symbol": "AAPL",
            "direction": "LONG",
            "confidence": confidence,
            "entry": "100.00",
            "stop_loss": "99.00",
            "take_profit": "103.00",
            "reasoning": [],
        },
    )


async def test_handler_produces_plan_linked_to_recommendation() -> None:
    handle = make_handler(DemoPlanEngine(equity=Decimal("100000"), risk_pct=1.0))
    env = recommendation_envelope()
    out = await handle(env)

    assert len(out) == 1
    plan = out[0]
    assert plan.event == "trade.plan.v1"
    assert plan.source == "vibetrading"
    assert Decimal(plan.payload["position_size"]) == Decimal("1000")
    assert plan.payload["mode"] == "demo"
    # Links back to the exact recommendation event.
    assert plan.payload["recommendation_event_id"] == str(env.event_id)


async def test_handler_emits_nothing_on_low_confidence() -> None:
    handle = make_handler(DemoPlanEngine(min_confidence=0.6))
    out = await handle(recommendation_envelope(confidence=0.3))
    assert out == []
