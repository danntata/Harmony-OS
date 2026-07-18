"""Plan engines: size a recommendation into an executable trade plan.

`demo` sizes from a configured account equity + risk-per-trade (offline).
`vibetrading` is the real path into the pinned HKUDS/Vibe-Trading service and
its mandate gate / position sizing (activated in Phase 7).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from typing import Literal, Protocol, runtime_checkable

from harmony_core.events import TradeRecommendationV1

TradeMode = Literal["demo", "live"]


@dataclass(frozen=True)
class TradePlan:
    symbol: str
    direction: Literal["LONG", "SHORT"]
    entry: Decimal
    stop_loss: Decimal
    take_profit: Decimal
    position_size: Decimal
    risk_pct: float
    strategy: str
    mode: TradeMode


@runtime_checkable
class PlanEngine(Protocol):
    name: str

    async def plan(self, rec: TradeRecommendationV1) -> TradePlan | None: ...


def size_position(equity: Decimal, risk_pct: float, entry: Decimal, stop_loss: Decimal) -> Decimal:
    """Units such that a stop-out loses ~risk_pct of equity. 0 if no stop distance."""
    stop_distance = abs(entry - stop_loss)
    if stop_distance == 0:
        return Decimal("0")
    risk_amount = equity * (Decimal(str(risk_pct)) / Decimal("100"))
    units = risk_amount / stop_distance
    return units.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)


class DemoPlanEngine:
    """Deterministic sizing from a fixed account equity — offline demo/paper."""

    name = "demo"

    def __init__(
        self,
        *,
        equity: Decimal = Decimal("100000"),
        risk_pct: float = 1.0,
        strategy: str = "demo-momentum",
        mode: TradeMode = "demo",
        min_confidence: float = 0.6,
    ) -> None:
        self._equity = equity
        self._risk_pct = risk_pct
        self._strategy = strategy
        self._mode = mode
        self._min_confidence = min_confidence

    async def plan(self, rec: TradeRecommendationV1) -> TradePlan | None:
        # Low-confidence signals don't become plans — a light pre-risk filter.
        if rec.confidence < self._min_confidence:
            return None
        size = size_position(self._equity, self._risk_pct, rec.entry, rec.stop_loss)
        if size <= 0:
            return None
        return TradePlan(
            symbol=rec.symbol,
            direction=rec.direction,
            entry=rec.entry,
            stop_loss=rec.stop_loss,
            take_profit=rec.take_profit,
            position_size=size,
            risk_pct=self._risk_pct,
            strategy=self._strategy,
            mode=self._mode,
        )


class VibeTradingEngine:
    """Real engine: delegate sizing/validation to the pinned Vibe-Trading service.

    Never imports upstream internals — calls the service and maps the result.
    Activated once the AI Provider Gateway (Phase 7) can propagate settings.
    """

    name = "vibetrading"

    def __init__(self, base_url: str | None = None, mode: TradeMode = "demo") -> None:
        self._base_url = base_url
        self._mode = mode

    async def plan(self, rec: TradeRecommendationV1) -> TradePlan | None:
        raise NotImplementedError(
            "VibeTradingEngine is wired in Phase 7 (AI Provider Gateway); "
            "run with HARMONY_ENGINE=demo until then."
        )


def get_engine(
    name: str,
    *,
    base_url: str | None = None,
    equity: Decimal = Decimal("100000"),
    risk_pct: float = 1.0,
    strategy: str = "demo-momentum",
    mode: TradeMode = "demo",
) -> PlanEngine:
    if name == "demo":
        return DemoPlanEngine(equity=equity, risk_pct=risk_pct, strategy=strategy, mode=mode)
    if name == "vibetrading":
        return VibeTradingEngine(base_url=base_url, mode=mode)
    raise ValueError(f"unknown plan engine: {name!r}")
