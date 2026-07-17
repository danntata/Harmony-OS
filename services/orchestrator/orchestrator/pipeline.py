"""Pipeline observation: republish every pipeline event as a status event."""

from __future__ import annotations

import logging

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope, PipelineStage

logger = logging.getLogger(__name__)

STATUS_EVENT = "pipeline.status.v1"

STAGE_BY_EVENT: dict[str, PipelineStage] = {
    "market.snapshot.v1": "fincept",
    "trade.recommendation.v1": "tradingagents",
    "trade.plan.v1": "vibetrading",
    "trade.approved.v1": "risk",
    "trade.rejected.v1": "risk",
    "trade.executed.v1": "broker",
}


async def handle_event(envelope: EventEnvelope, bus: EventBus) -> EventEnvelope | None:
    """Publish a ``pipeline.status.v1`` for each observed pipeline event.

    Status events themselves are never republished (no feedback loops), and
    events outside the pipeline are ignored.
    """
    stage = STAGE_BY_EVENT.get(envelope.event)
    if stage is None:
        if envelope.event != STATUS_EVENT:
            logger.debug("ignoring non-pipeline event %s", envelope.event)
        return None

    status = EventEnvelope(
        event=STATUS_EVENT,
        source="orchestrator",
        correlation_id=envelope.correlation_id,
        payload={
            "stage": stage,
            "status": "received",
            "ref_event_id": str(envelope.event_id),
        },
    )
    await bus.publish(status)
    logger.info("pipeline %s: %s (%s)", stage, envelope.event, envelope.event_id)
    return status
