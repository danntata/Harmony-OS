"""StageWorker: consume events of interest, produce downstream events.

The shared spine of every pipeline adapter (TradingAgents, Vibe-Trading, Risk,
Broker). Each stage subscribes to one or more event types, runs a handler, and
publishes the resulting events — with the correlation id carried through so a
whole pipeline run stays traceable end to end.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope

logger = logging.getLogger(__name__)

StageHandler = Callable[[EventEnvelope], Awaitable[list[EventEnvelope]]]


class StageWorker:
    def __init__(
        self,
        bus: EventBus,
        *,
        group: str,
        consumer: str,
        handles: set[str],
        handler: StageHandler,
    ) -> None:
        self._bus = bus
        self._group = group
        self._consumer = consumer
        self._handles = handles
        self._handler = handler

    async def run(self, *, stop: asyncio.Event | None = None, block_ms: int = 5000) -> None:
        await self._bus.consume(
            self._group, self._consumer, self._on_event, block_ms=block_ms, stop=stop
        )

    async def _on_event(self, envelope: EventEnvelope) -> None:
        if envelope.event not in self._handles:
            return
        results = await self._handler(envelope)
        for result in results:
            # Propagate correlation so downstream stages share one run id.
            if result.correlation_id is None and envelope.correlation_id is not None:
                result = result.model_copy(update={"correlation_id": envelope.correlation_id})
            await self._bus.publish(result)
            logger.info(
                "%s: %s → %s", self._group, envelope.event, result.event
            )
