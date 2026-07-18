"""Vibe-Trading adapter: trade.recommendation.v1 → trade.plan.v1."""

from __future__ import annotations

import asyncio
import logging
import signal
from typing import cast

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope, TradeMode, TradeRecommendationV1
from harmony_core.stage import StageWorker

from vibetrading_adapter.config import Settings, load_settings
from vibetrading_adapter.engine import PlanEngine, get_engine

logger = logging.getLogger(__name__)

SOURCE = "vibetrading"


def make_handler(engine: PlanEngine) -> object:
    async def handle(envelope: EventEnvelope) -> list[EventEnvelope]:
        rec = TradeRecommendationV1.model_validate(envelope.payload)
        plan = await engine.plan(rec)
        if plan is None:
            logger.info("no plan for %s (confidence %.2f)", rec.symbol, rec.confidence)
            return []
        out = EventEnvelope(
            event="trade.plan.v1",
            source=SOURCE,
            payload={
                "symbol": plan.symbol,
                "direction": plan.direction,
                "entry": str(plan.entry),
                "stop_loss": str(plan.stop_loss),
                "take_profit": str(plan.take_profit),
                "position_size": str(plan.position_size),
                "risk_pct": plan.risk_pct,
                "strategy": plan.strategy,
                "mode": plan.mode,
                # Links the plan back to the recommendation that produced it.
                "recommendation_event_id": str(envelope.event_id),
            },
        )
        return [out]

    return handle


async def run(settings: Settings) -> None:
    bus = EventBus(settings.redis_url)
    engine = get_engine(
        settings.engine,
        base_url=settings.vibetrading_url,
        equity=settings.account_equity,
        risk_pct=settings.risk_pct,
        strategy=settings.strategy,
        mode=cast(TradeMode, settings.mode),
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    settings.heartbeat_file.touch()
    worker = StageWorker(
        bus,
        group="vibetrading",
        consumer="vibetrading-1",
        handles={"trade.recommendation.v1"},
        handler=make_handler(engine),  # type: ignore[arg-type]
    )
    logger.info("vibetrading adapter running with engine=%s mode=%s", engine.name, settings.mode)

    async def beat() -> None:
        while not stop.is_set():
            settings.heartbeat_file.touch()
            try:
                await asyncio.wait_for(stop.wait(), timeout=15)
            except TimeoutError:
                pass

    try:
        await asyncio.gather(worker.run(stop=stop), beat())
    finally:
        await bus.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(run(load_settings()))


if __name__ == "__main__":
    main()
