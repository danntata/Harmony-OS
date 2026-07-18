"""Pure technical-indicator math over a close-price series (oldest → newest)."""

from __future__ import annotations

from collections.abc import Sequence


def ema(values: Sequence[float], period: int) -> float:
    """Exponential moving average, seeded at the first value, alpha = 2/(period+1)."""
    if len(values) < period:
        raise ValueError(f"ema needs at least {period} values, got {len(values)}")
    alpha = 2.0 / (period + 1)
    result = float(values[0])
    for value in values[1:]:
        result = alpha * float(value) + (1 - alpha) * result
    return result


def rsi(values: Sequence[float], period: int = 14) -> float:
    """Wilder's RSI, clamped to [0, 100]."""
    if len(values) <= period:
        raise ValueError(f"rsi needs more than {period} values, got {len(values)}")
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        change = float(values[i]) - float(values[i - 1])
        if change >= 0:
            gains += change
        else:
            losses -= change
    avg_gain = gains / period
    avg_loss = losses / period
    for i in range(period + 1, len(values)):
        change = float(values[i]) - float(values[i - 1])
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def regime(closes: Sequence[float]) -> str:
    """Trend label from the EMA20/EMA50 relationship."""
    if len(closes) < 50:
        return "unknown"
    fast = ema(closes, 20)
    slow = ema(closes, 50)
    if slow == 0:
        return "unknown"
    spread = (fast - slow) / abs(slow)
    if spread > 0.001:
        return "risk-on"
    if spread < -0.001:
        return "risk-off"
    return "neutral"
