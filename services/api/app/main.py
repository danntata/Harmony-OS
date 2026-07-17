"""FastAPI gateway: health, recent events, WebSocket stream, dev ingestion."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app import __version__
from app.config import Settings, load_settings
from harmony_core import EventEnvelope, validate_envelope
from harmony_core.bus import EventBus

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await app.state.bus.close()

    app = FastAPI(title="Harmony OS API", version=__version__, lifespan=lifespan)
    app.state.bus = EventBus(settings.redis_url)
    app.state.settings = settings

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "api", "version": __version__}

    @app.get("/v1/events/recent")
    async def recent_events(limit: int = 50) -> list[dict[str, Any]]:
        events = await app.state.bus.read_recent(count=min(limit, 200))
        return [event.model_dump(mode="json") for event in events]

    @app.post("/v1/events", status_code=202)
    async def publish_event(body: dict[str, Any]) -> dict[str, str]:
        if not settings.dev_ingest:
            raise HTTPException(status_code=403, detail="dev ingestion is disabled")
        try:
            envelope = validate_envelope(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        entry_id = await app.state.bus.publish(envelope)
        return {"entry_id": entry_id, "event_id": str(envelope.event_id)}

    @app.websocket("/v1/stream")
    async def stream(websocket: WebSocket) -> None:
        await websocket.accept()
        stop = asyncio.Event()

        async def forward(envelope: EventEnvelope) -> None:
            await websocket.send_text(envelope.model_dump_json())

        consumer = f"ws-{uuid.uuid4().hex[:8]}"
        task = asyncio.create_task(
            app.state.bus.consume("api-ws", consumer, forward, stop=stop)
        )
        try:
            while True:
                await websocket.receive_text()  # keepalive / client pings
        except WebSocketDisconnect:
            pass
        finally:
            stop.set()
            task.cancel()

    return app


app = create_app()
