import math
from decimal import Decimal
from uuid import uuid4

from harmony_core.registry import validate_envelope

from fincept_bridge.providers import Quote
from fincept_bridge.snapshot import build_snapshot


def make_quote(n: int = 60) -> Quote:
    history = [100.0 + i for i in range(n)]
    return Quote(symbol="AAPL", price=history[-1], history=history, source="synthetic")


def test_builds_valid_snapshot_envelope() -> None:
    corr = uuid4()
    env = build_snapshot(make_quote(), correlation_id=corr)

    assert env.event == "market.snapshot.v1"
    assert env.source == "fincept-bridge"
    assert env.correlation_id == corr
    # Round-trips through the registry (envelope + payload validation).
    validate_envelope(env.model_dump(mode="json"))


def test_snapshot_payload_contents() -> None:
    env = build_snapshot(make_quote())
    payload = env.payload

    assert payload["symbol"] == "AAPL"
    assert Decimal(str(payload["price"])) == Decimal("159.0")
    assert payload["data_source"] == "synthetic"
    assert payload["regime"] in {"risk-on", "risk-off", "neutral", "unknown"}
    indicators = payload["indicators"]
    for key in ("ema20", "ema50", "rsi14"):
        assert key in indicators
        assert math.isfinite(indicators[key])


def test_short_history_omits_uncomputable_indicators() -> None:
    env = build_snapshot(make_quote(n=10))  # < 14, so no rsi; < 20/50, no emas
    indicators = env.payload["indicators"]
    assert "ema20" not in indicators
    assert "ema50" not in indicators
    assert "rsi14" not in indicators
    assert env.payload["regime"] == "unknown"
    # Still a valid snapshot.
    validate_envelope(env.model_dump(mode="json"))
