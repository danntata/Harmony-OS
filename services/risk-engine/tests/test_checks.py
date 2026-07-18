from decimal import Decimal

from harmony_core.events import TradePlanV1
from risk_engine.checks import PortfolioState, RiskLimits, evaluate


def plan(risk_pct: float = 1.0, size: str = "100", entry: str = "100", symbol: str = "AAPL") -> TradePlanV1:
    return TradePlanV1.model_validate(
        {
            "symbol": symbol,
            "direction": "LONG",
            "entry": entry,
            "stop_loss": "99",
            "take_profit": "103",
            "position_size": size,
            "risk_pct": risk_pct,
            "strategy": "demo",
            "mode": "demo",
            "recommendation_event_id": "11111111-1111-1111-1111-111111111111",
        }
    )


def fresh_state(equity: str = "100000") -> PortfolioState:
    return PortfolioState(equity=Decimal(equity))


LIMITS = RiskLimits()


def test_clean_plan_is_approved() -> None:
    decision = evaluate(plan(), fresh_state(), LIMITS, kill_engaged=False)
    assert decision.approved
    assert all(v == "pass" for v in decision.checks.values())
    assert decision.notional == Decimal("10000")


def test_kill_switch_rejects_everything() -> None:
    decision = evaluate(plan(), fresh_state(), LIMITS, kill_engaged=True)
    assert not decision.approved
    assert decision.checks["kill_switch"] == "fail"
    assert "kill switch" in (decision.reason or "")


def test_risk_per_trade_limit() -> None:
    decision = evaluate(plan(risk_pct=5.0), fresh_state(), LIMITS, kill_engaged=False)
    assert not decision.approved
    assert decision.checks["risk_per_trade"] == "fail"


def test_position_limit() -> None:
    state = PortfolioState(equity=Decimal("100000"), open_positions=10, open_symbols=frozenset(str(i) for i in range(10)))
    decision = evaluate(plan(), state, LIMITS, kill_engaged=False)
    assert not decision.approved
    assert decision.checks["position_limit"] == "fail"


def test_portfolio_heat_limit() -> None:
    state = PortfolioState(equity=Decimal("100000"), open_positions=3, open_risk_pct=5.5)
    decision = evaluate(plan(risk_pct=1.0), state, LIMITS, kill_engaged=False)
    assert not decision.approved
    assert decision.checks["portfolio_heat"] == "fail"


def test_daily_loss_limit() -> None:
    state = PortfolioState(equity=Decimal("100000"), daily_loss_pct=5.0)
    decision = evaluate(plan(), state, LIMITS, kill_engaged=False)
    assert not decision.approved
    assert decision.checks["daily_loss_limit"] == "fail"


def test_exposure_limit() -> None:
    # notional = 5000 * 100 = 500k > 3× 100k equity.
    decision = evaluate(plan(size="5000", entry="100"), fresh_state(), LIMITS, kill_engaged=False)
    assert not decision.approved
    assert decision.checks["exposure_limit"] == "fail"


def test_reopening_same_symbol_does_not_double_count_position() -> None:
    state = PortfolioState(
        equity=Decimal("100000"), open_positions=1, open_symbols=frozenset({"AAPL"})
    )
    decision = evaluate(plan(symbol="AAPL"), state, LIMITS, kill_engaged=False)
    assert decision.checks["position_limit"] == "pass"
