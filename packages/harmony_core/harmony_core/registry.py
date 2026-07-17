"""Runtime registry mapping event names to payload schemas."""

from __future__ import annotations

import warnings
from typing import Any

from pydantic import BaseModel

from harmony_core.events import (
    EventEnvelope,
    MarketSnapshotV1,
    PipelineStatusV1,
    TradeApprovedV1,
    TradeExecutedV1,
    TradePlanV1,
    TradeRecommendationV1,
    TradeRejectedV1,
)

PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "market.snapshot.v1": MarketSnapshotV1,
    "trade.recommendation.v1": TradeRecommendationV1,
    "trade.plan.v1": TradePlanV1,
    "trade.approved.v1": TradeApprovedV1,
    "trade.rejected.v1": TradeRejectedV1,
    "trade.executed.v1": TradeExecutedV1,
    "pipeline.status.v1": PipelineStatusV1,
}


class UnknownEventWarning(UserWarning):
    """Raised (as a warning) for envelopes whose event name has no registered schema.

    Unknown events pass envelope-only validation so plugins can introduce new
    event types without touching core code.
    """


def validate_envelope(data: dict[str, Any] | str | bytes) -> EventEnvelope:
    """Validate envelope structure and, when registered, the payload schema."""
    if isinstance(data, (str, bytes)):
        envelope = EventEnvelope.model_validate_json(data)
    else:
        envelope = EventEnvelope.model_validate(data)

    model = PAYLOAD_MODELS.get(envelope.event)
    if model is None:
        warnings.warn(
            f"no registered payload schema for event {envelope.event!r}",
            UnknownEventWarning,
            stacklevel=2,
        )
    else:
        model.model_validate(envelope.payload)
    return envelope
