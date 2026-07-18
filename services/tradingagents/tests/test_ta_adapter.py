from uuid import uuid4

import fakeredis.aioredis

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope
from tradingagents_adapter.engine import DemoEngine
from tradingagents_adapter.main import make_handler


def make_bus() -> EventBus:
    bus = EventBus("redis://test/0")
    bus._redis = fakeredis.aioredis.FakeRedis(decode_responses=True)  # type: ignore[attr-defined]
    return bus


def snapshot_envelope(regime: str) -> EventEnvelope:
    return EventEnvelope(
        event="market.snapshot.v1",
        source="fincept-bridge",
        correlation_id=uuid4(),
        payload={
            "symbol": "AAPL",
            "price": "100.00",
            "indicators": {"ema20": 105.0, "ema50": 100.0, "rsi14": 55.0},
            "regime": regime,
            "as_of": "2026-07-18T00:00:00Z",
            "data_source": "synthetic",
        },
    )


async def test_handler_produces_recommendation_for_tradeable_snapshot() -> None:
    handle = make_handler(DemoEngine())
    env = snapshot_envelope("risk-on")
    out = await handle(env)

    assert len(out) == 1
    rec = out[0]
    assert rec.event == "trade.recommendation.v1"
    assert rec.source == "tradingagents"
    assert rec.payload["symbol"] == "AAPL"
    assert rec.payload["direction"] == "LONG"


async def test_handler_emits_nothing_on_no_trade() -> None:
    handle = make_handler(DemoEngine())
    out = await handle(snapshot_envelope("neutral"))
    assert out == []
