"""Recommendation engines. `demo` is offline/deterministic; `tradingagents` is
the real path into the pinned upstream (activated in Phase 7).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal, Protocol, runtime_checkable

from harmony_core.events import MarketSnapshotV1

Direction = Literal["LONG", "SHORT"]

# Stop distance as a fraction of price (ATR proxy until real ATR lands), 3R target.
STOP_FRACTION = 0.01
REWARD_MULTIPLE = 3.0


@dataclass(frozen=True)
class Recommendation:
    symbol: str
    direction: Direction
    confidence: float
    entry: Decimal
    stop_loss: Decimal
    take_profit: Decimal
    reasoning: list[str] = field(default_factory=list)


@runtime_checkable
class RecommendationEngine(Protocol):
    name: str

    async def analyze(self, snapshot: MarketSnapshotV1) -> Recommendation | None: ...


def _levels(price: Decimal, direction: Direction) -> tuple[Decimal, Decimal]:
    stop_dist = price * Decimal(str(STOP_FRACTION))
    reward = stop_dist * Decimal(str(REWARD_MULTIPLE))
    if direction == "LONG":
        return price - stop_dist, price + reward
    return price + stop_dist, price - reward


def _confidence(indicators: dict[str, float]) -> float:
    ema20 = indicators.get("ema20")
    ema50 = indicators.get("ema50")
    if not ema20 or not ema50 or ema50 == 0:
        return 0.5
    spread = abs(ema20 - ema50) / abs(ema50)
    return max(0.5, min(0.95, 0.5 + spread * 20))


class DemoEngine:
    """Deterministic recommendations from indicators/regime — offline demo/paper."""

    name = "demo"

    async def analyze(self, snapshot: MarketSnapshotV1) -> Recommendation | None:
        rsi = snapshot.indicators.get("rsi14")
        regime = snapshot.regime
        direction: Direction | None = None
        reasoning: list[str] = []

        if regime == "risk-on" and (rsi is None or rsi < 70):
            direction = "LONG"
            reasoning = ["EMA20 above EMA50 (uptrend)", "RSI not overbought"]
        elif regime == "risk-off" and (rsi is None or rsi > 30):
            direction = "SHORT"
            reasoning = ["EMA20 below EMA50 (downtrend)", "RSI not oversold"]
        if direction is None:
            return None

        price = snapshot.price
        stop_loss, take_profit = _levels(price, direction)
        return Recommendation(
            symbol=snapshot.symbol,
            direction=direction,
            confidence=round(_confidence(snapshot.indicators), 4),
            entry=price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            reasoning=reasoning,
        )


class TradingAgentsEngine:
    """Real engine: delegate to the pinned TauricResearch/TradingAgents service.

    The adapter never imports upstream internals — it calls the service and maps
    its decision to a Recommendation. Fully activated once the AI Provider
    Gateway (Phase 7) can propagate the active provider profile into the
    upstream's config. Until then it declines rather than guess.
    """

    name = "tradingagents"

    def __init__(self, base_url: str | None = None) -> None:
        self._base_url = base_url

    async def analyze(self, snapshot: MarketSnapshotV1) -> Recommendation | None:
        raise NotImplementedError(
            "TradingAgentsEngine is wired in Phase 7 (AI Provider Gateway); "
            "run with HARMONY_ENGINE=demo until then."
        )


def get_engine(name: str, *, base_url: str | None = None) -> RecommendationEngine:
    if name == "demo":
        return DemoEngine()
    if name == "tradingagents":
        return TradingAgentsEngine(base_url=base_url)
    raise ValueError(f"unknown recommendation engine: {name!r}")
