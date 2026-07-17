from uuid import uuid4

import fakeredis.aioredis

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope
from orchestrator.pipeline import handle_event


def make_bus() -> EventBus:
    bus = EventBus("redis://test/0")
    bus._redis = fakeredis.aioredis.FakeRedis(decode_responses=True)  # type: ignore[attr-defined]
    return bus


def make_recommendation() -> EventEnvelope:
    return EventEnvelope(
        event="trade.recommendation.v1",
        source="tradingagents",
        correlation_id=uuid4(),
        payload={
            "symbol": "XAUUSD",
            "direction": "LONG",
            "confidence": 0.9,
            "entry": "3345.20",
            "stop_loss": "3336.10",
            "take_profit": "3368.50",
            "reasoning": [],
        },
    )


async def test_pipeline_event_publishes_status() -> None:
    bus = make_bus()
    event = make_recommendation()

    status = await handle_event(event, bus)

    assert status is not None
    assert status.event == "pipeline.status.v1"
    assert status.source == "orchestrator"
    assert status.correlation_id == event.correlation_id
    assert status.payload["stage"] == "tradingagents"
    assert status.payload["ref_event_id"] == str(event.event_id)

    published = await bus.read_recent(count=10)
    assert [e.event for e in published] == ["pipeline.status.v1"]


async def test_status_event_is_not_republished() -> None:
    bus = make_bus()
    status_event = EventEnvelope(
        event="pipeline.status.v1",
        source="orchestrator",
        payload={"stage": "risk", "status": "received", "ref_event_id": str(uuid4())},
    )

    result = await handle_event(status_event, bus)

    assert result is None
    assert await bus.read_recent(count=10) == []


async def test_unknown_event_is_ignored() -> None:
    bus = make_bus()
    unknown = EventEnvelope(event="custom.thing.v1", source="plugin", payload={})

    result = await handle_event(unknown, bus)

    assert result is None
    assert await bus.read_recent(count=10) == []
