"""FastAPI gateway: auth, vault, health, events, WebSocket stream."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import jwt as pyjwt
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app import __version__
from app.config import Settings, load_settings
from app.db import init_db, make_engine, make_session_factory
from app.deps import require_role
from app.journal import record_execution
from app.models import Role
from app.ratelimit import RateLimiter
from app.routes import ai, auth, journal, risk, system, vault
from app.secrets_store import SecretsStore
from app.security import decode_access_token
from harmony_core import EventEnvelope, validate_envelope
from harmony_core.bus import EventBus

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await init_db(app.state.engine)
        # Background journal consumer: persist every executed trade.
        journal_stop = asyncio.Event()

        async def journal_handler(envelope: EventEnvelope) -> None:
            if envelope.event == "trade.executed.v1":
                await record_execution(app.state.session_factory, envelope)

        journal_task = asyncio.create_task(
            app.state.bus.consume("journal", "journal-1", journal_handler, stop=journal_stop)
        )
        yield
        journal_stop.set()
        journal_task.cancel()
        await app.state.bus.close()
        await app.state.engine.dispose()

    app = FastAPI(title="Harmony OS API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.secrets = SecretsStore(settings.secrets_dir)
    app.state.bus = EventBus(settings.redis_url)
    app.state.engine = make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.limiter = RateLimiter(app.state.bus.redis)

    app.include_router(auth.router)
    app.include_router(vault.router)
    app.include_router(risk.router)
    app.include_router(ai.router)
    app.include_router(system.router)
    app.include_router(journal.router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "api", "version": __version__}

    @app.get("/v1/events/recent", dependencies=[require_role(Role.VIEWER)])
    async def recent_events(limit: int = 50) -> list[dict[str, Any]]:
        events = await app.state.bus.read_recent(count=min(limit, 200))
        return [event.model_dump(mode="json") for event in events]

    @app.post("/v1/events", status_code=202, dependencies=[require_role(Role.OWNER)])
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
        # Authenticate before accepting: token arrives as ?token= (browsers
        # can't set Authorization on WebSocket handshakes).
        token = websocket.query_params.get("token")
        if not token:
            await websocket.close(code=4401)
            return
        try:
            decode_access_token(token, app.state.secrets.jwt_secret)
        except pyjwt.InvalidTokenError:
            await websocket.close(code=4401)
            return

        await websocket.accept()
        stop = asyncio.Event()

        async def forward(envelope: EventEnvelope) -> None:
            await websocket.send_text(envelope.model_dump_json())

        consumer = f"ws-{uuid.uuid4().hex[:8]}"
        task = asyncio.create_task(app.state.bus.consume("api-ws", consumer, forward, stop=stop))
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            stop.set()
            task.cancel()

    return app


app = create_app()
