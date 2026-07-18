"""Redis Streams event bus — the only transport between Harmony services."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import cast

import redis.asyncio as aioredis
from pydantic import ValidationError

from harmony_core.events import EventEnvelope

logger = logging.getLogger(__name__)

DEFAULT_STREAM = "harmony.events"
MAX_STREAM_LENGTH = 10_000

Handler = Callable[[EventEnvelope], Awaitable[None]]


class EventBus:
    def __init__(self, redis_url: str, stream: str = DEFAULT_STREAM) -> None:
        self.stream = stream
        # socket_timeout must stay None: consume() issues blocking XREADGROUP
        # calls, and a client-side read timeout would tear the socket down
        # mid-block (observed with redis-py 8 defaults).
        self._redis: aioredis.Redis = aioredis.from_url(
            redis_url,
            decode_responses=True,
            socket_timeout=None,
            socket_connect_timeout=10,
        )

    @property
    def redis(self) -> aioredis.Redis:
        """The underlying client, for co-located redis uses (rate limiting)."""
        return self._redis

    async def publish(self, envelope: EventEnvelope) -> str:
        # decode_responses=True makes every reply str, but redis-py's stubs
        # keep the bytes|str unions — hence the casts throughout.
        entry_id = await self._redis.xadd(
            self.stream,
            {"data": envelope.model_dump_json()},
            maxlen=MAX_STREAM_LENGTH,
            approximate=True,
        )
        return cast(str, entry_id)

    async def read_recent(self, count: int = 50) -> list[EventEnvelope]:
        """Newest first. Entries that fail validation are skipped."""
        entries = cast(
            list[tuple[str, dict[str, str]]],
            await self._redis.xrevrange(self.stream, count=count),
        )
        events: list[EventEnvelope] = []
        for entry_id, fields in entries:
            envelope = self._parse(entry_id, fields)
            if envelope is not None:
                events.append(envelope)
        return events

    async def consume(
        self,
        group: str,
        consumer: str,
        handler: Handler,
        *,
        block_ms: int = 5000,
        stop: asyncio.Event | None = None,
        retry_delay: float = 1.0,
    ) -> None:
        """Consume new events in ``group`` until ``stop`` is set.

        Entries are XACKed after the handler returns; malformed entries are
        acked and skipped so they can never wedge the group. Transient Redis
        errors (timeouts, dropped connections) are logged and retried after
        ``retry_delay`` seconds — the loop must outlive Redis restarts.
        """
        try:
            await self._redis.xgroup_create(self.stream, group, id="0", mkstream=True)
        except aioredis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

        while stop is None or not stop.is_set():
            try:
                response = cast(
                    list[tuple[str, list[tuple[str, dict[str, str]]]]] | None,
                    await self._redis.xreadgroup(
                        group, consumer, {self.stream: ">"}, count=10, block=block_ms
                    ),
                )
            except (TimeoutError, aioredis.ConnectionError, aioredis.TimeoutError) as exc:
                logger.warning("event bus read failed (%s); retrying", exc)
                await asyncio.sleep(retry_delay)
                continue
            for _stream, entries in response or []:
                for entry_id, fields in entries:
                    envelope = self._parse(entry_id, fields)
                    if envelope is None:
                        await self._redis.xack(self.stream, group, entry_id)
                        continue
                    await handler(envelope)
                    await self._redis.xack(self.stream, group, entry_id)

    async def close(self) -> None:
        await self._redis.aclose()

    def _parse(self, entry_id: str, fields: dict[str, str]) -> EventEnvelope | None:
        raw = fields.get("data")
        if raw is None:
            logger.warning("stream entry %s has no data field; skipping", entry_id)
            return None
        try:
            return EventEnvelope.model_validate_json(raw)
        except ValidationError:
            logger.warning("stream entry %s is not a valid envelope; skipping", entry_id)
            return None
