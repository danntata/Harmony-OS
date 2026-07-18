"""Turn a provider Quote into a validated market.snapshot.v1 envelope."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from harmony_core.events import EventEnvelope
from harmony_core.registry import validate_envelope

from fincept_bridge.indicators import ema, regime, rsi
from fincept_bridge.providers import Quote

SOURCE = "fincept-bridge"


def _compute_indicators(history: list[float]) -> dict[str, float]:
    indicators: dict[str, float] = {}
    if len(history) >= 20:
        indicators["ema20"] = ema(history, 20)
    if len(history) >= 50:
        indicators["ema50"] = ema(history, 50)
    if len(history) > 14:
        indicators["rsi14"] = rsi(history, 14)
    return indicators


def build_snapshot(quote: Quote, *, correlation_id: UUID | None = None) -> EventEnvelope:
    payload = {
        "symbol": quote.symbol,
        "price": str(Decimal(str(quote.price))),
        "indicators": _compute_indicators(quote.history),
        "news": [],
        "regime": regime(quote.history),
        "as_of": datetime.now(UTC).isoformat(),
        "data_source": quote.source,
    }
    envelope = EventEnvelope(event="market.snapshot.v1", source=SOURCE, payload=payload)
    if correlation_id is not None:
        envelope = envelope.model_copy(update={"correlation_id": correlation_id})
    # Fail loud if we ever emit a malformed snapshot.
    validate_envelope(envelope.model_dump(mode="json"))
    return envelope
