from decimal import Decimal

import pytest

from harmony_core.events import TradeRecommendationV1
from vibetrading_adapter.engine import (
    DemoPlanEngine,
    VibeTradingEngine,
    get_engine,
    size_position,
)


def rec(confidence: float = 0.8) -> TradeRecommendationV1:
    return TradeRecommendationV1.model_validate(
        {
            "symbol": "AAPL",
            "direction": "LONG",
            "confidence": confidence,
            "entry": "100.00",
            "stop_loss": "99.00",
            "take_profit": "103.00",
            "reasoning": [],
        }
    )


def test_size_position_risks_expected_amount() -> None:
    # equity 100k, risk 1% = $1000; stop distance $1 → 1000 units.
    size = size_position(Decimal("100000"), 1.0, Decimal("100"), Decimal("99"))
    assert size == Decimal("1000")


def test_size_position_zero_when_no_stop_distance() -> None:
    assert size_position(Decimal("100000"), 1.0, Decimal("100"), Decimal("100")) == Decimal("0")


async def test_demo_engine_builds_plan() -> None:
    plan = await DemoPlanEngine(equity=Decimal("100000"), risk_pct=1.0).plan(rec())
    assert plan is not None
    assert plan.symbol == "AAPL"
    assert plan.position_size == Decimal("1000")
    assert plan.risk_pct == 1.0
    assert plan.mode == "demo"
    assert plan.strategy == "demo-momentum"


async def test_demo_engine_rejects_low_confidence() -> None:
    assert await DemoPlanEngine(min_confidence=0.6).plan(rec(confidence=0.4)) is None


def test_get_engine_factory() -> None:
    assert get_engine("demo").name == "demo"
    assert isinstance(get_engine("vibetrading"), VibeTradingEngine)
    with pytest.raises(ValueError):
        get_engine("nope")


async def test_real_engine_declines_until_phase7() -> None:
    with pytest.raises(NotImplementedError):
        await VibeTradingEngine().plan(rec())
