import pytest

from fincept_bridge.indicators import ema, regime, rsi


def test_ema_matches_hand_computed() -> None:
    # EMA with period 3 (alpha = 0.5) over [1, 2, 3, 4, 5], seeded at first value.
    # e0=1; e1=.5*2+.5*1=1.5; e2=.5*3+.5*1.5=2.25; e3=.5*4+.5*2.25=3.125;
    # e4=.5*5+.5*3.125=4.0625
    assert ema([1, 2, 3, 4, 5], 3) == pytest.approx(4.0625, abs=1e-9)


def test_ema_requires_enough_history() -> None:
    with pytest.raises(ValueError):
        ema([1, 2], 3)


def test_rsi_of_monotonic_up_is_near_100() -> None:
    assert rsi(list(range(1, 30)), 14) == pytest.approx(100.0, abs=1e-6)


def test_rsi_of_monotonic_down_is_near_zero() -> None:
    assert rsi(list(range(30, 1, -1)), 14) == pytest.approx(0.0, abs=1e-6)


def test_rsi_of_flat_series_is_fifty() -> None:
    assert rsi([50.0] * 20, 14) == pytest.approx(50.0, abs=1e-6)


def test_rsi_requires_enough_history() -> None:
    with pytest.raises(ValueError):
        rsi([1, 2, 3], 14)


def test_regime_flags_uptrend_and_downtrend() -> None:
    up = [float(i) for i in range(1, 61)]  # steadily rising
    down = [float(i) for i in range(60, 0, -1)]
    assert regime(up) == "risk-on"
    assert regime(down) == "risk-off"


def test_regime_neutral_when_flat() -> None:
    assert regime([100.0] * 60) == "neutral"


def test_regime_unknown_when_insufficient_history() -> None:
    assert regime([1.0, 2.0, 3.0]) == "unknown"
