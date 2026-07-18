"""Risk Engine: final gate on trade.plan.v1 → trade.approved.v1 | trade.rejected.v1."""

from __future__ import annotations

import asyncio
import logging
import signal

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope, TradePlanV1
from harmony_core.stage import StageWorker

from risk_engine.checks import RiskLimits, evaluate
from risk_engine.config import Settings, load_settings
from risk_engine.state import PortfolioStore

logger = logging.getLogger(__name__)

SOURCE = "harmony-risk"


def make_handler(store: PortfolioStore, limits: RiskLimits) -> object:
    async def handle(envelope: EventEnvelope) -> list[EventEnvelope]:
        plan = TradePlanV1.model_validate(envelope.payload)
        state = await store.load()
        kill = await store.is_kill_engaged()
        decision = evaluate(plan, state, limits, kill_engaged=kill)

        if decision.approved:
            await store.record_open(plan.symbol, plan.risk_pct, decision.notional)
            payload = {
                "plan_event_id": str(envelope.event_id),
                "checks": decision.checks,
                # Executable order snapshot for the Broker Gateway.
                "symbol": plan.symbol,
                "direction": plan.direction,
                "position_size": str(plan.position_size),
                "entry": str(plan.entry),
                "mode": plan.mode,
            }
            event = "trade.approved.v1"
            logger.info("APPROVED %s %s", plan.symbol, plan.direction)
        else:
            payload = {
                "plan_event_id": str(envelope.event_id),
                "checks": decision.checks,
                "reason": decision.reason or "risk check failed",
            }
            event = "trade.rejected.v1"
            logger.info("REJECTED %s: %s", plan.symbol, decision.reason)

        return [EventEnvelope(event=event, source=SOURCE, payload=payload)]

    return handle


async def run(settings: Settings) -> None:
    bus = EventBus(settings.redis_url)
    store = PortfolioStore(bus.redis, equity=settings.account_equity)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    settings.heartbeat_file.touch()
    worker = StageWorker(
        bus,
        group="risk-engine",
        consumer="risk-engine-1",
        handles={"trade.plan.v1"},
        handler=make_handler(store, settings.limits()),  # type: ignore[arg-type]
    )
    logger.info("risk engine running (equity=%s, limits=%s)", settings.account_equity, settings.limits())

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
