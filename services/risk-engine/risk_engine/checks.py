"""Pure risk checks. The Risk Engine is the final gate — nothing reaches a
broker without passing every check here, in any execution mode (spec §8).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from harmony_core.events import TradePlanV1

CheckResult = dict[str, str]  # check name -> "pass" | "fail"


@dataclass(frozen=True)
class RiskLimits:
    max_risk_pct_per_trade: float = 2.0
    max_open_positions: int = 10
    max_portfolio_heat_pct: float = 6.0  # sum of open risk across positions
    max_daily_loss_pct: float = 5.0
    max_gross_exposure_mult: float = 3.0  # gross notional <= N × equity


@dataclass(frozen=True)
class PortfolioState:
    equity: Decimal
    open_positions: int = 0
    open_risk_pct: float = 0.0
    gross_exposure: Decimal = Decimal("0")
    daily_loss_pct: float = 0.0
    # Symbols already open — re-approving an open symbol replaces its risk
    # rather than stacking a new position.
    open_symbols: frozenset[str] = frozenset()


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    checks: CheckResult
    reason: str | None = None
    notional: Decimal = Decimal("0")


def evaluate(
    plan: TradePlanV1,
    state: PortfolioState,
    limits: RiskLimits,
    *,
    kill_engaged: bool,
) -> RiskDecision:
    checks: CheckResult = {}
    reasons: list[str] = []
    notional = plan.position_size * plan.entry
    is_new_symbol = plan.symbol not in state.open_symbols

    def record(name: str, ok: bool, message: str) -> None:
        checks[name] = "pass" if ok else "fail"
        if not ok:
            reasons.append(message)

    record("kill_switch", not kill_engaged, "automation kill switch engaged")
    record(
        "daily_loss_limit",
        state.daily_loss_pct < limits.max_daily_loss_pct,
        f"daily loss {state.daily_loss_pct:.2f}% ≥ limit {limits.max_daily_loss_pct:.2f}%",
    )
    record(
        "risk_per_trade",
        plan.risk_pct <= limits.max_risk_pct_per_trade,
        f"risk {plan.risk_pct:.2f}% > max {limits.max_risk_pct_per_trade:.2f}%",
    )
    projected_positions = state.open_positions + (1 if is_new_symbol else 0)
    record(
        "position_limit",
        projected_positions <= limits.max_open_positions,
        f"open positions {projected_positions} > max {limits.max_open_positions}",
    )
    projected_heat = state.open_risk_pct + plan.risk_pct
    record(
        "portfolio_heat",
        projected_heat <= limits.max_portfolio_heat_pct,
        f"portfolio heat {projected_heat:.2f}% > max {limits.max_portfolio_heat_pct:.2f}%",
    )
    exposure_cap = state.equity * Decimal(str(limits.max_gross_exposure_mult))
    record(
        "exposure_limit",
        (state.gross_exposure + notional) <= exposure_cap,
        f"gross exposure {state.gross_exposure + notional} > cap {exposure_cap}",
    )

    approved = all(v == "pass" for v in checks.values())
    return RiskDecision(
        approved=approved,
        checks=checks,
        reason=None if approved else "; ".join(reasons),
        notional=notional,
    )
