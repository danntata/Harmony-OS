"""Fincept bridge entrypoint: poll the watchlist, publish market snapshots."""

from __future__ import annotations

import asyncio
import logging
import signal
from uuid import uuid4

from harmony_core.bus import EventBus

from fincept_bridge.config import Settings, load_settings
from fincept_bridge.providers import MarketDataProvider, ProviderError, get_provider
from fincept_bridge.snapshot import build_snapshot

logger = logging.getLogger(__name__)


async def run_once(
    bus: EventBus, provider: MarketDataProvider, symbols: list[str]
) -> list[str]:
    """Fetch, build and publish a snapshot for each symbol; return event ids.

    A single symbol's provider failure is logged and skipped — one bad symbol
    never aborts the batch, and the headless pipeline keeps flowing.
    """
    published: list[str] = []
    for symbol in symbols:
        try:
            quote = await provider.fetch(symbol)
        except ProviderError as exc:
            logger.warning("skipping %s: %s", symbol, exc)
            continue
        # Each snapshot starts a new pipeline run; the id threads through every
        # downstream stage for the "Explain This Trade" audit trail.
        envelope = build_snapshot(quote, correlation_id=uuid4())
        await bus.publish(envelope)
        published.append(str(envelope.event_id))
        logger.info("published snapshot for %s (%s)", symbol, quote.source)
    return published


async def run(settings: Settings) -> None:
    bus = EventBus(settings.redis_url)
    provider = get_provider(settings.provider)
    stop = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    logger.info(
        "fincept-bridge polling %s via %s every %ss",
        settings.watchlist,
        provider.name,
        settings.poll_interval_s,
    )
    try:
        while not stop.is_set():
            settings.heartbeat_file.touch()
            await run_once(bus, provider, settings.watchlist)
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.poll_interval_s)
            except TimeoutError:
                pass
    finally:
        await bus.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(run(load_settings()))


if __name__ == "__main__":
    main()
