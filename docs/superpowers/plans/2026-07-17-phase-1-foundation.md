# Harmony OS Phase 1 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bootstrap the Harmony OS monorepo with the event backbone (schemas + Redis Streams bus), the API and Orchestrator services, a frontend shell, and a runnable Docker Compose core profile.

**Architecture:** A shared Python package `harmony-core` defines the versioned event envelope, payload schemas, and a Redis Streams event bus. The FastAPI `api` service exposes health, recent events, and a WebSocket stream. The `orchestrator` service consumes every event and republishes `pipeline.status.v1`. Everything runs under Docker Compose (postgres, redis, api, orchestrator, frontend, nginx) with healthchecks.

**Tech Stack:** Python 3.12+ (Pydantic v2, FastAPI, redis-py, arq later), pytest + fakeredis, Next.js + React + Tailwind (frontend shell), Nginx, Docker Compose, GitHub Actions.

## Global Constraints

- Docker Compose only; no Kubernetes. Core profile services in this phase: `frontend, api, orchestrator, postgres, redis, nginx`.
- Slim base images: `python:3.12-slim`, `node:20-alpine`; multi-stage builds; healthcheck on every service; containers run non-root.
- Internal services (Postgres, Redis, api, orchestrator, frontend) expose no host ports; only Nginx is published.
- All events use the versioned envelope (`<domain>.<name>.v<N>`), validated with Pydantic; schema registry doc in `docs/events/`.
- Strong typing: mypy strict for Python, TypeScript strict for frontend.
- README documents the Fincept AGPL personal-use constraint verbatim from the spec.

---

### Task 1: Repo scaffold

**Files:**
- Create: `README.md`, `ROADMAP.md`, `.gitignore`, `.env.example`, `Makefile`, `docs/SPEC.md` (copy of master spec), `docs/events/README.md`

**Interfaces:**
- Produces: repo layout `packages/harmony_core`, `services/api`, `services/orchestrator`, `frontend/`, `infra/nginx/`.

- [x] **Step 1:** Write README (what Harmony OS is/is not, division of responsibility, license compliance section, one-command install), `.gitignore` (python, node, .env, .venv), `.env.example` (POSTGRES_*, REDIS_URL, API_PORT), Makefile (`test`, `lint`, `up`, `down`).
- [x] **Step 2:** Copy master spec to `docs/SPEC.md`; create `docs/events/README.md` schema registry with the envelope definition and the six pipeline events.
- [x] **Step 3:** Commit: `chore: scaffold harmony-os repo`.

### Task 2: harmony-core — event envelope + schemas + registry

**Files:**
- Create: `packages/harmony_core/pyproject.toml`, `packages/harmony_core/harmony_core/__init__.py`, `events.py`, `registry.py`
- Test: `packages/harmony_core/tests/test_events.py`

**Interfaces:**
- Produces:
  - `EventEnvelope(BaseModel)`: fields `event: str` (pattern `^[a-z_]+\.[a-z_]+\.v\d+$`), `source: str`, `timestamp: datetime` (default now, UTC), `event_id: UUID` (default uuid4), `correlation_id: UUID | None`, `payload: dict`.
  - Payload models: `MarketSnapshotV1`, `TradeRecommendationV1` (symbol, direction Literal["LONG","SHORT"], confidence 0–1, entry/stop_loss/take_profit Decimal, reasoning list[str]), `TradePlanV1`, `TradeApprovedV1`, `TradeRejectedV1`, `TradeExecutedV1`, `PipelineStatusV1`.
  - `registry.PAYLOAD_MODELS: dict[str, type[BaseModel]]`, `registry.validate_envelope(data: dict) -> EventEnvelope` (validates envelope AND payload against registered model; unknown event names pass envelope-only with a `UnknownEventWarning`).

- [x] **Step 1:** Write failing tests: envelope round-trip, bad event name rejected, confidence >1 rejected, `validate_envelope` returns typed payload, unknown event warns.
- [x] **Step 2:** Run pytest — expect failures (module missing).
- [x] **Step 3:** Implement `events.py` + `registry.py` minimal to pass.
- [x] **Step 4:** Run pytest — expect pass. mypy clean.
- [x] **Step 5:** Commit: `feat(core): event envelope, payload schemas, registry`.

### Task 3: harmony-core — Redis Streams event bus

**Files:**
- Create: `packages/harmony_core/harmony_core/bus.py`
- Test: `packages/harmony_core/tests/test_bus.py` (fakeredis)

**Interfaces:**
- Produces: `EventBus(redis_url: str, stream: str = "harmony.events")` with async methods:
  - `publish(envelope: EventEnvelope) -> str` (returns stream id; stores envelope as JSON in field `data`)
  - `read_recent(count: int = 50) -> list[EventEnvelope]` (XREVRANGE, newest first)
  - `consume(group: str, consumer: str, handler: Callable[[EventEnvelope], Awaitable[None]], *, block_ms=5000, stop: asyncio.Event | None)` — creates group if missing (MKSTREAM), XREADGROUP loop, XACK after successful handler, invalid entries acked and skipped.

- [x] **Step 1:** Failing tests: publish→read_recent round-trip; consume delivers to handler and acks; malformed entry skipped.
- [x] **Step 2:** Run pytest — fail. Implement `bus.py`. Run — pass. mypy clean.
- [x] **Step 3:** Commit: `feat(core): redis streams event bus`.

### Task 4: API service

**Files:**
- Create: `services/api/pyproject.toml`, `services/api/app/__init__.py`, `config.py`, `main.py`, `services/api/Dockerfile`
- Test: `services/api/tests/test_api.py`

**Interfaces:**
- Consumes: `harmony_core.EventBus`, `EventEnvelope`.
- Produces HTTP API: `GET /health` → `{"status":"ok","service":"api","version":...}`; `GET /v1/events/recent?limit=50` → list of envelopes; `WS /v1/stream` → pushes each new event as JSON (backed by `EventBus.consume` with group `api-ws`). `POST /v1/events` (dev-only, gated by `HARMONY_DEV_INGEST=1`) publishes a validated envelope — used by smoke tests.
- `Settings(BaseSettings)`: `redis_url` (default `redis://redis:6379/0`), `dev_ingest: bool = False`.

- [x] **Step 1:** Failing tests (httpx ASGI + fakeredis): health 200; POST event then recent returns it; POST rejected when dev_ingest off; invalid envelope 422.
- [x] **Step 2:** Implement app; run tests — pass; mypy clean.
- [x] **Step 3:** Dockerfile: multi-stage `python:3.12-slim`, non-root `harmony` user, `HEALTHCHECK` on `/health`, uvicorn entrypoint.
- [x] **Step 4:** Commit: `feat(api): health, recent events, ws stream, dev ingest`.

### Task 5: Orchestrator service

**Files:**
- Create: `services/orchestrator/pyproject.toml`, `orchestrator/__init__.py`, `orchestrator/main.py`, `orchestrator/pipeline.py`, `services/orchestrator/Dockerfile`
- Test: `services/orchestrator/tests/test_pipeline.py`

**Interfaces:**
- Consumes: `EventBus.consume(group="orchestrator", ...)`.
- Produces: `pipeline.handle_event(envelope, bus) -> EventEnvelope | None` — for each pipeline event (`market.snapshot.v1`, `trade.recommendation.v1`, `trade.plan.v1`, `trade.approved.v1`, `trade.rejected.v1`, `trade.executed.v1`) publishes `pipeline.status.v1` `{stage, status:"received", ref_event_id}`; ignores `pipeline.status.v1` itself (no loops).

- [x] **Step 1:** Failing tests: recommendation event → status event published with stage `tradingagents`; status event → returns None (no republish).
- [x] **Step 2:** Implement; tests pass; mypy clean.
- [x] **Step 3:** Dockerfile (same pattern as api, healthcheck = process liveness via `python -c` heartbeat file).
- [x] **Step 4:** Commit: `feat(orchestrator): consumer loop with pipeline status events`.

### Task 6: Frontend shell

**Files:**
- Create: `frontend/package.json`, `tsconfig.json`, `next.config.mjs`, `postcss.config.mjs`, `app/layout.tsx`, `app/globals.css`, `app/page.tsx`, `frontend/Dockerfile`, `.dockerignore`

**Interfaces:**
- Produces: Next.js (standalone output) dark-mode Mission Control shell: header with amber DEMO pill, four placeholder glass panels (Fincept Intelligence, AI Analysts, Strategy & Automation, Broker), pipeline strip. Design tokens per spec: bg `#09090B`, surfaces layered, radius 20–28px, Inter, electric-blue accent. No client data fetching yet (Phase 9 wires live data).

- [x] **Step 1:** Write app files with strict TS; design tokens in globals.css.
- [x] **Step 2:** Dockerfile: `node:20-alpine` multi-stage (deps → build → standalone runner, non-root), healthcheck on `/`.
- [x] **Step 3:** Verify via `docker build` (no local node). Commit: `feat(frontend): mission control shell`.

### Task 7: Compose core profile + nginx

**Files:**
- Create: `docker-compose.yml`, `infra/nginx/nginx.conf`

**Interfaces:**
- Produces: services `postgres` (16-alpine, healthcheck pg_isready), `redis` (7-alpine, healthcheck ping, appendonly), `api`, `orchestrator`, `frontend`, `nginx` (published `8080:80`; proxies `/` → frontend:3000, `/api/` → api:8000, `/api/v1/stream` WS upgrade). Internal `harmony` network; no other host ports. TLS + security headers land in Phase 2.

- [x] **Step 1:** Write compose + nginx conf; `docker compose config -q` passes.
- [x] **Step 2:** `docker compose up -d --build`; all healthchecks green; `curl localhost:8080/api/health` ok; POST dev event visible in `GET /api/v1/events/recent` and orchestrator logs show status republish.
- [x] **Step 3:** Commit: `feat(infra): docker compose core profile with nginx entrypoint`.

### Task 8: CI

**Files:**
- Create: `.github/workflows/ci.yml`

- [x] **Step 1:** Workflow: ruff + mypy + pytest over `packages/ + services/`, `pip-audit`, frontend `npm ci && npm run build`, Trivy image scan (non-blocking initially).
- [x] **Step 2:** Commit: `ci: lint, typecheck, tests, dependency scan`.

## Self-Review

- Spec coverage: Phase 1 intentionally covers Sections 2 (skeleton), 3 (lightweight constraints), 13, 14 partially; remaining sections mapped to phases 2–10 in ROADMAP.md.
- Placeholder scan: none — payload field lists are defined in Task 2 interfaces.
- Type consistency: `EventEnvelope`/`EventBus` names consistent across Tasks 2–5.
