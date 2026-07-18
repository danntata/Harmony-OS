from decimal import Decimal

import pytest

from harmony_core.events import MarketSnapshotV1
from tradingagents_adapter.engine import DemoEngine, TradingAgentsEngine, get_engine


def snap(regime: str, rsi: float | None = 50.0, ema20: float = 105, ema50: float = 100) -> MarketSnapshotV1:
    indicators: dict[str, float] = {"ema20": ema20, "ema50": ema50}
    if rsi is not None:
        indicators["rsi14"] = rsi
    return MarketSnapshotV1.model_validate(
        {
            "symbol": "AAPL",
            "price": "100.00",
            "indicators": indicators,
            "regime": regime,
            "as_of": "2026-07-18T00:00:00Z",
        }
    )


async def test_demo_long_on_risk_on() -> None:
    rec = await DemoEngine().analyze(snap("risk-on", rsi=55))
    assert rec is not None
    assert rec.direction == "LONG"
    assert rec.entry == Decimal("100.00")
    assert rec.stop_loss < rec.entry < rec.take_profit
    # 3R: reward distance == 3× risk distance.
    risk = rec.entry - rec.stop_loss
    reward = rec.take_profit - rec.entry
    assert reward == pytest.approx(float(risk) * 3, rel=1e-6)
    assert 0.5 <= rec.confidence <= 0.95


async def test_demo_short_on_risk_off() -> None:
    rec = await DemoEngine().analyze(snap("risk-off", rsi=45, ema20=95, ema50=100))
    assert rec is not None
    assert rec.direction == "SHORT"
    assert rec.take_profit < rec.entry < rec.stop_loss


async def test_demo_no_trade_when_neutral() -> None:
    assert await DemoEngine().analyze(snap("neutral")) is None


async def test_demo_no_long_when_overbought() -> None:
    assert await DemoEngine().analyze(snap("risk-on", rsi=75)) is None


def test_get_engine_factory() -> None:
    assert get_engine("demo").name == "demo"
    assert isinstance(get_engine("tradingagents"), TradingAgentsEngine)
    with pytest.raises(ValueError):
        get_engine("nope")


async def test_real_engine_declines_until_phase7() -> None:
    with pytest.raises(NotImplementedError):
        await TradingAgentsEngine().analyze(snap("risk-on"))
