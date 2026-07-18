import fakeredis.aioredis

from harmony_core.bus import EventBus

from fincept_bridge.main import run_once
from fincept_bridge.providers import ProviderError, Quote


class FakeProvider:
    name = "fake"

    def __init__(self, fail_for: set[str] | None = None) -> None:
        self._fail_for = fail_for or set()

    async def fetch(self, symbol: str) -> Quote:
        if symbol in self._fail_for:
            raise ProviderError(f"boom for {symbol}")
        history = [100.0 + i for i in range(60)]
        return Quote(symbol=symbol, price=history[-1], history=history, source=self.name)


def make_bus() -> EventBus:
    bus = EventBus("redis://test/0")
    bus._redis = fakeredis.aioredis.FakeRedis(decode_responses=True)  # type: ignore[attr-defined]
    return bus


async def test_run_once_publishes_snapshot_per_symbol() -> None:
    bus = make_bus()
    published = await run_once(bus, FakeProvider(), ["BTC-USD", "AAPL"])

    assert len(published) == 2
    events = await bus.read_recent(count=10)
    assert {e.event for e in events} == {"market.snapshot.v1"}
    assert {e.payload["symbol"] for e in events} == {"BTC-USD", "AAPL"}
    assert all(e.source == "fincept-bridge" for e in events)


async def test_run_once_skips_failing_symbol_but_publishes_rest() -> None:
    bus = make_bus()
    provider = FakeProvider(fail_for={"BROKEN"})

    published = await run_once(bus, provider, ["BROKEN", "AAPL"])

    assert len(published) == 1
    events = await bus.read_recent(count=10)
    assert {e.payload["symbol"] for e in events} == {"AAPL"}
