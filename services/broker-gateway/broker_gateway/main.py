"""Broker Gateway: trade.approved.v1 → route to adapter → trade.executed.v1."""

from __future__ import annotations

import asyncio
import logging
import signal
from decimal import Decimal

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope, TradeApprovedV1
from harmony_core.stage import StageWorker

from broker_gateway.adapter import BrokerAdapter, Order
from broker_gateway.config import Settings, load_settings

logger = logging.getLogger(__name__)

SOURCE = "broker-gateway"


def make_handler(adapter: BrokerAdapter) -> object:
    async def handle(envelope: EventEnvelope) -> list[EventEnvelope]:
        approved = TradeApprovedV1.model_validate(envelope.payload)
        if approved.symbol is None or approved.direction is None:
            logger.warning("approval %s missing order snapshot; skipping", envelope.event_id)
            return []

        order = Order(
            symbol=approved.symbol,
            direction=approved.direction,
            quantity=approved.position_size or Decimal("0"),
            price=approved.entry or Decimal("0"),
            mode=approved.mode or adapter.mode,
        )
        fill = await adapter.place_order(order)
        logger.info("%s %s %s → %s @ %s", order.mode, order.symbol, order.direction, fill.status, fill.fill_price)

        return [
            EventEnvelope(
                event="trade.executed.v1",
                source=SOURCE,
                payload={
                    "plan_event_id": str(approved.plan_event_id),
                    "broker": adapter.name,
                    "order_id": fill.order_id,
                    "status": fill.status,
                    "fill_price": str(fill.fill_price) if fill.fill_price is not None else None,
                    "mode": order.mode,
                    "symbol": order.symbol,
                    "direction": order.direction,
                },
            )
        ]

    return handle


async def run(settings: Settings) -> None:
    from broker_gateway.adapter import get_adapter

    bus = EventBus(settings.redis_url)
    adapter = get_adapter(settings.broker, mode=settings.mode)  # type: ignore[arg-type]
    await adapter.connect()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    settings.heartbeat_file.touch()
    worker = StageWorker(
        bus,
        group="broker-gateway",
        consumer="broker-gateway-1",
        handles={"trade.approved.v1"},
        handler=make_handler(adapter),  # type: ignore[arg-type]
    )
    logger.info("broker gateway running (broker=%s mode=%s)", adapter.name, settings.mode)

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
