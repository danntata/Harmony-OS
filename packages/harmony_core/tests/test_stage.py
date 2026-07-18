import asyncio
from uuid import uuid4

import fakeredis.aioredis

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope
from harmony_core.stage import StageWorker


def make_bus() -> EventBus:
    bus = EventBus("redis://test/0")
    bus._redis = fakeredis.aioredis.FakeRedis(decode_responses=True)  # type: ignore[attr-defined]
    return bus


def snapshot(corr: object = None) -> EventEnvelope:
    return EventEnvelope(
        event="market.snapshot.v1",
        source="fincept-bridge",
        correlation_id=corr,  # type: ignore[arg-type]
        payload={"symbol": "AAPL", "price": "100", "as_of": "2026-07-18T00:00:00Z"},
    )


async def test_stage_worker_handles_matching_event_and_propagates_correlation() -> None:
    bus = make_bus()
    corr = uuid4()
    await bus.publish(snapshot(corr))

    seen: list[EventEnvelope] = []
    stop = asyncio.Event()

    async def handle(env: EventEnvelope) -> list[EventEnvelope]:
        seen.append(env)
        out = EventEnvelope(
            event="trade.recommendation.v1",
            source="tradingagents",
            payload={
                "symbol": "AAPL",
                "direction": "LONG",
                "confidence": 0.8,
                "entry": "100",
                "stop_loss": "98",
                "take_profit": "106",
                "reasoning": [],
            },
        )
        stop.set()
        return [out]

    worker = StageWorker(
        bus,
        group="tradingagents",
        consumer="c1",
        handles={"market.snapshot.v1"},
        handler=handle,
    )
    await asyncio.wait_for(worker.run(stop=stop, block_ms=50), timeout=5)

    assert [e.event for e in seen] == ["market.snapshot.v1"]
    published = await bus.read_recent(count=10)
    rec = next(e for e in published if e.event == "trade.recommendation.v1")
    # Correlation id flows from the input snapshot to the produced recommendation.
    assert rec.correlation_id == corr


async def test_stage_worker_ignores_non_matching_events() -> None:
    # Exercise dispatch directly: an unhandled event triggers neither the
    # handler nor any publish. (The blocking consume loop is covered above.)
    bus = make_bus()
    called = False

    async def handle(env: EventEnvelope) -> list[EventEnvelope]:
        nonlocal called
        called = True
        return []

    worker = StageWorker(
        bus, group="g", consumer="c", handles={"market.snapshot.v1"}, handler=handle
    )
    status = EventEnvelope(
        event="pipeline.status.v1",
        source="orchestrator",
        payload={"stage": "risk", "status": "received", "ref_event_id": str(uuid4())},
    )
    await worker._on_event(status)

    assert called is False
    assert await bus.read_recent(count=10) == []
