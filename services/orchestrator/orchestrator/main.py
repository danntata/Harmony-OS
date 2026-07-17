"""Orchestrator entrypoint: consume the event stream until stopped."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import socket
from pathlib import Path

from harmony_core.bus import EventBus
from harmony_core.events import EventEnvelope

from orchestrator.pipeline import handle_event

logger = logging.getLogger(__name__)

HEARTBEAT_FILE = Path(os.environ.get("HARMONY_HEARTBEAT_FILE", "/tmp/orchestrator-alive"))


async def run() -> None:
    redis_url = os.environ.get("HARMONY_REDIS_URL", "redis://redis:6379/0")
    bus = EventBus(redis_url)
    stop = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    async def handler(envelope: EventEnvelope) -> None:
        HEARTBEAT_FILE.touch()
        await handle_event(envelope, bus)

    HEARTBEAT_FILE.touch()
    consumer = f"orchestrator-{socket.gethostname()}"
    logger.info("orchestrator consuming as %s", consumer)
    try:
        await bus.consume("orchestrator", consumer, handler, stop=stop)
    finally:
        await bus.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(run())


if __name__ == "__main__":
    main()
