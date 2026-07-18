from decimal import Decimal
from uuid import uuid4

import fakeredis.aioredis

from harmony_core.events import EventEnvelope
from risk_engine.checks import RiskLimits
from risk_engine.main import make_handler
from risk_engine.state import PortfolioStore


def make_store() -> PortfolioStore:
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    return PortfolioStore(redis, equity=Decimal("100000"))


def plan_envelope(risk_pct: float = 1.0, symbol: str = "AAPL") -> EventEnvelope:
    return EventEnvelope(
        event="trade.plan.v1",
        source="vibetrading",
        correlation_id=uuid4(),
        payload={
            "symbol": symbol,
            "direction": "LONG",
            "entry": "100",
            "stop_loss": "99",
            "take_profit": "103",
            "position_size": "100",
            "risk_pct": risk_pct,
            "strategy": "demo",
            "mode": "demo",
            "recommendation_event_id": str(uuid4()),
        },
    )


async def test_clean_plan_approved_and_state_updated() -> None:
    store = make_store()
    handle = make_handler(store, RiskLimits())
    env = plan_envelope()

    out = await handle(env)
    assert len(out) == 1
    assert out[0].event == "trade.approved.v1"
    assert out[0].source == "harmony-risk"
    assert out[0].payload["plan_event_id"] == str(env.event_id)

    # Portfolio state now reflects the open position.
    state = await store.load()
    assert state.open_positions == 1
    assert "AAPL" in state.open_symbols


async def test_kill_switch_rejects() -> None:
    store = make_store()
    await store.engage_kill()
    handle = make_handler(store, RiskLimits())

    out = await handle(plan_envelope())
    assert out[0].event == "trade.rejected.v1"
    assert "kill switch" in out[0].payload["reason"]

    await store.clear_kill()
    out2 = await handle(plan_envelope())
    assert out2[0].event == "trade.approved.v1"


async def test_over_limit_risk_rejected() -> None:
    store = make_store()
    handle = make_handler(store, RiskLimits(max_risk_pct_per_trade=2.0))
    out = await handle(plan_envelope(risk_pct=5.0))
    assert out[0].event == "trade.rejected.v1"
    assert out[0].payload["checks"]["risk_per_trade"] == "fail"
