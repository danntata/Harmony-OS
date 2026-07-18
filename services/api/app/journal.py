"""Trading journal: persist every executed trade for the audit trail and
performance analytics. Runs as a background consumer inside the API service.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from harmony_core.events import EventEnvelope, TradeExecutedV1

from app.models import JournalEntry

logger = logging.getLogger(__name__)


async def record_execution(
    session_factory: async_sessionmaker[AsyncSession], envelope: EventEnvelope
) -> None:
    """Persist a trade.executed.v1 event; idempotent on event_id."""
    executed = TradeExecutedV1.model_validate(envelope.payload)
    async with session_factory() as session:
        existing = (
            await session.execute(
                select(JournalEntry).where(JournalEntry.event_id == str(envelope.event_id))
            )
        ).scalar_one_or_none()
        if existing is not None:
            return
        session.add(
            JournalEntry(
                event_id=str(envelope.event_id),
                correlation_id=str(envelope.correlation_id) if envelope.correlation_id else None,
                symbol=executed.symbol,
                direction=executed.direction,
                broker=executed.broker,
                order_id=executed.order_id,
                status=executed.status,
                fill_price=str(executed.fill_price) if executed.fill_price is not None else None,
                mode=executed.mode,
            )
        )
        await session.commit()
