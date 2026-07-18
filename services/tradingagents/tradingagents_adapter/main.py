"""TradingAgents adapter: market.snapshot.v1 → trade.recommendation.v1."""

from __future__ import annotations

import asyncio
import logging
import signal

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope, MarketSnapshotV1
from harmony_core.stage import StageWorker

from tradingagents_adapter.config import Settings, load_settings
from tradingagents_adapter.engine import RecommendationEngine, get_engine

logger = logging.getLogger(__name__)

SOURCE = "tradingagents"


def make_handler(engine: RecommendationEngine) -> object:
    async def handle(envelope: EventEnvelope) -> list[EventEnvelope]:
        snapshot = MarketSnapshotV1.model_validate(envelope.payload)
        rec = await engine.analyze(snapshot)
        if rec is None:
            logger.info("no trade for %s (%s)", snapshot.symbol, snapshot.regime)
            return []
        out = EventEnvelope(
            event="trade.recommendation.v1",
            source=SOURCE,
            payload={
                "symbol": rec.symbol,
                "direction": rec.direction,
                "confidence": rec.confidence,
                "entry": str(rec.entry),
                "stop_loss": str(rec.stop_loss),
                "take_profit": str(rec.take_profit),
                "reasoning": rec.reasoning,
            },
        )
        return [out]

    return handle


async def run(settings: Settings) -> None:
    bus = EventBus(settings.redis_url)
    engine = get_engine(settings.engine, base_url=settings.tradingagents_url)
    stop = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    settings.heartbeat_file.touch()
    worker = StageWorker(
        bus,
        group="tradingagents",
        consumer="tradingagents-1",
        handles={"market.snapshot.v1"},
        handler=make_handler(engine),  # type: ignore[arg-type]
    )
    logger.info("tradingagents adapter running with engine=%s", engine.name)
    try:
        await _heartbeat_and_run(worker, settings, stop)
    finally:
        await bus.close()


async def _heartbeat_and_run(
    worker: StageWorker, settings: Settings, stop: asyncio.Event
) -> None:
    async def beat() -> None:
        while not stop.is_set():
            settings.heartbeat_file.touch()
            try:
                await asyncio.wait_for(stop.wait(), timeout=15)
            except TimeoutError:
                pass

    await asyncio.gather(worker.run(stop=stop), beat())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(run(load_settings()))


if __name__ == "__main__":
    main()
