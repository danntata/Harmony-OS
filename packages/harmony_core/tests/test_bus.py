import asyncio

import fakeredis.aioredis
import pytest

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope


@pytest.fixture
def bus() -> EventBus:
    b = EventBus("redis://test/0")
    b._redis = fakeredis.aioredis.FakeRedis(decode_responses=True)  # type: ignore[attr-defined]
    return b


def make_event(symbol: str = "XAUUSD") -> EventEnvelope:
    return EventEnvelope(
        event="trade.recommendation.v1",
        source="tradingagents",
        payload={
            "symbol": symbol,
            "direction": "LONG",
            "confidence": 0.9,
            "entry": "3345.20",
            "stop_loss": "3336.10",
            "take_profit": "3368.50",
            "reasoning": [],
        },
    )


async def test_publish_and_read_recent(bus: EventBus) -> None:
    first = make_event("XAUUSD")
    second = make_event("EURUSD")
    await bus.publish(first)
    await bus.publish(second)

    recent = await bus.read_recent(count=10)
    assert [e.payload["symbol"] for e in recent] == ["EURUSD", "XAUUSD"]
    assert recent[0].event_id == second.event_id


async def test_consume_delivers_and_acks(bus: EventBus) -> None:
    received: list[EventEnvelope] = []
    stop = asyncio.Event()

    async def handler(envelope: EventEnvelope) -> None:
        received.append(envelope)
        stop.set()

    event = make_event()
    await bus.publish(event)
    await asyncio.wait_for(
        bus.consume("test-group", "c1", handler, block_ms=50, stop=stop), timeout=5
    )

    assert [e.event_id for e in received] == [event.event_id]
    pending = await bus._redis.xpending(bus.stream, "test-group")  # type: ignore[attr-defined]
    assert pending["pending"] == 0


async def test_consume_retries_after_transient_redis_error(bus: EventBus) -> None:
    event = make_event()
    await bus.publish(event)

    real_xreadgroup = bus._redis.xreadgroup  # type: ignore[attr-defined]
    calls = {"n": 0}

    async def flaky_xreadgroup(*args: object, **kwargs: object) -> object:
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("simulated socket timeout")
        return await real_xreadgroup(*args, **kwargs)

    bus._redis.xreadgroup = flaky_xreadgroup  # type: ignore[attr-defined]

    received: list[EventEnvelope] = []
    stop = asyncio.Event()

    async def handler(envelope: EventEnvelope) -> None:
        received.append(envelope)
        stop.set()

    await asyncio.wait_for(
        bus.consume("test-group", "c1", handler, block_ms=50, stop=stop, retry_delay=0.01),
        timeout=5,
    )
    assert [e.event_id for e in received] == [event.event_id]
    assert calls["n"] >= 2


async def test_consume_skips_malformed_entries(bus: EventBus) -> None:
    await bus._redis.xadd(bus.stream, {"data": "not json"})  # type: ignore[attr-defined]
    good = make_event()
    await bus.publish(good)

    received: list[EventEnvelope] = []
    stop = asyncio.Event()

    async def handler(envelope: EventEnvelope) -> None:
        received.append(envelope)
        stop.set()

    await asyncio.wait_for(
        bus.consume("test-group", "c1", handler, block_ms=50, stop=stop), timeout=5
    )
    assert [e.event_id for e in received] == [good.event_id]
