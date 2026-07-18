# Harmony OS Phase 3 — Fincept Bridge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A headless `fincept-bridge` service that periodically fetches market data for a configured watchlist and publishes `market.snapshot.v1` events onto the bus — the first stage of the trading pipeline — without ever depending on Fincept's GUI.

**Architecture:** A provider abstraction (`MarketDataProvider` protocol) decouples the service from any single data source. Two providers ship: `yahoo` (real data via yfinance) and `synthetic` (deterministic random-walk, for offline/demo and smoke tests). Pure functions compute indicators (EMA, RSI) and a simple regime heuristic from a price series; a `SnapshotBuilder` turns a provider `Quote` into a validated `MarketSnapshotV1`. A poll loop publishes one snapshot per symbol per interval. Every snapshot honestly labels its `data_source`. The optional Fincept Qt GUI (Xvfb + noVNC) is a separate `--profile fincept-gui` compose profile, off by default and documented, not part of the headless path.

**Tech Stack:** Python 3.12, harmony-core (bus + events), yfinance (yahoo provider), pytest + fakeredis, arq/asyncio poll loop.

## Global Constraints

- Core pipeline runs fully headless; never block on the Fincept GUI. If a data source is unavailable, degrade gracefully and label the source honestly.
- `market.snapshot.v1` payload (existing, immutable): `symbol`, `price`, `indicators`, `news`, `regime`, `as_of`. Phase 3 adds ONE backward-compatible optional field `data_source: str | None` — an additive, non-breaking change (no version bump).
- Bridge is the only producer of `market.snapshot.v1`; `source` envelope field = `fincept-bridge`.
- Slim image (`python:3.12-slim`), non-root, healthcheck via heartbeat file (same pattern as orchestrator). No new host ports.
- mypy strict + ruff clean; TDD; network calls never happen in tests.

---

### Task 1: Additive `data_source` field on the snapshot schema
**Files:** `packages/harmony_core/harmony_core/events.py`, `docs/events/README.md`; test `packages/harmony_core/tests/test_events.py`
**Produces:** `MarketSnapshotV1` gains `data_source: str | None = None`. Registry doc updated.
- [ ] Failing test: a snapshot payload with `data_source="yahoo"` validates and round-trips; omitting it defaults to None. Implement. mypy/ruff. Commit.

### Task 2: Indicator math (pure functions)
**Files:** `services/fincept-bridge/fincept_bridge/indicators.py`; test `.../tests/test_indicators.py`
**Produces:**
- `ema(values: list[float], period: int) -> float` — exponential moving average of the last `period`-weighted series (standard smoothing `2/(period+1)`), raises `ValueError` if `len(values) < period`.
- `rsi(values: list[float], period: int = 14) -> float` — Wilder RSI over the series, clamped 0–100; raises `ValueError` if `len(values) <= period`.
- `regime(closes: list[float]) -> str` — `"risk-on"` if ema(20) > ema(50) (uptrend), `"risk-off"` if <, `"neutral"` if within 0.1%, `"unknown"` if insufficient history.
- [ ] Failing tests: EMA of a known series matches hand-computed value (tolerance 1e-6); RSI of a monotonic-up series ≈ 100, monotonic-down ≈ 0, flat series = 50; regime flags uptrend/downtrend/neutral/unknown; short series raises. Implement. Commit.

### Task 3: Provider abstraction + synthetic + yahoo
**Files:** `services/fincept-bridge/fincept_bridge/providers.py`; test `.../tests/test_providers.py`
**Interfaces:**
- `@dataclass Quote(symbol: str, price: float, history: list[float], source: str)` — `history` is recent closes, oldest→newest, for indicator math.
- `class MarketDataProvider(Protocol)`: `name: str`; `async def fetch(self, symbol: str) -> Quote`.
- `SyntheticProvider(seed: int = 0)`: deterministic seeded random-walk; `name="synthetic"`; `fetch` returns 60 points of history + last as price. Pure, no network.
- `YahooProvider()`: `name="yahoo"`; `fetch` calls yfinance in a thread (`asyncio.to_thread`) for ~3 months daily closes; raises `ProviderError` on empty/failed data.
- `get_provider(name: str) -> MarketDataProvider` factory; unknown name → `ValueError`.
- [ ] Failing tests (synthetic only — no network): synthetic fetch is deterministic for a seed, returns ≥ 50 history points, price == history[-1]; `get_provider("synthetic")` works, unknown raises. (Yahoo covered by a skipped/marked integration test.) Implement. Commit.

### Task 4: Snapshot builder
**Files:** `services/fincept-bridge/fincept_bridge/snapshot.py`; test `.../tests/test_snapshot.py`
**Interfaces:**
- `build_snapshot(quote: Quote, *, correlation_id: UUID | None = None) -> EventEnvelope` — event `market.snapshot.v1`, source `fincept-bridge`; payload `symbol`, `price` (Decimal via str), `indicators={"ema20","ema50","rsi14"}` (only those computable from history), `news=[]` (Phase 10 wires a news source), `regime`, `as_of` (UTC now), `data_source=quote.source`. Validates against the registry before returning.
- [ ] Failing tests: builds a valid envelope from a synthetic quote; indicators present and finite; `data_source` carried; envelope passes `validate_envelope`; a too-short history omits the uncomputable indicators without raising. Implement. Commit.

### Task 5: Bridge service (config + poll loop)
**Files:** `services/fincept-bridge/fincept_bridge/config.py`, `.../main.py`, `pyproject.toml`, `__init__.py`; test `.../tests/test_bridge.py`
**Interfaces:**
- `Settings(env_prefix="HARMONY_")`: `redis_url`, `provider: str = "synthetic"`, `watchlist: list[str] = ["BTC-USD","AAPL"]` (comma-separated env), `poll_interval_s: int = 30`, `heartbeat_file`.
- `run_once(bus, provider, symbols) -> list[str]` — fetch+build+publish each symbol; returns published event_ids; a single symbol's `ProviderError` is logged and skipped, never aborts the batch.
- `run(settings)` — loop calling `run_once` every `poll_interval_s`, touching heartbeat, until SIGINT/SIGTERM.
- [ ] Failing tests (fake provider + fakeredis): `run_once` publishes one `market.snapshot.v1` per symbol and they land via `bus.read_recent`; a provider that raises for one symbol still publishes the others. Implement. Commit.

### Task 6: Dockerfile + compose wiring
**Files:** `services/fincept-bridge/Dockerfile`, `docker-compose.yml`, `.env.example`
**Produces:** `fincept-bridge` service in the core profile (depends on redis healthy), env `HARMONY_PROVIDER`, `HARMONY_WATCHLIST`, `HARMONY_POLL_INTERVAL_S`; heartbeat healthcheck. Default provider `synthetic` so the stack demos offline; README/.env note how to switch to `yahoo`.
- [ ] Compose config validates; stack up; bridge publishes snapshots; `GET /api/v1/events/recent` (as Owner) shows `market.snapshot.v1` AND the orchestrator's `pipeline.status.v1` with stage `fincept`. Commit.

### Task 7: Optional Fincept GUI profile (documented scaffold)
**Files:** `docker-compose.fincept-gui.yml` (or profile in main compose), `docs/fincept-gui.md`
**Produces:** an off-by-default `--profile fincept-gui` service definition (Xvfb + noVNC) with a documented note that it runs the real Fincept Qt app for the optional Workspace tab, is Linux/X11 dev-only per Fincept's own docs, and is never on the headless pipeline path. No pipeline dependency.
- [ ] Doc + profile skeleton present; `docker compose config` still valid without the profile. Commit.

## Self-Review
- Spec §2 "Fincept integration reality": headless bridge primary ✓, providers fill gaps with honest labeling (`data_source`) ✓, GUI optional profile off by default ✓, never blocks pipeline ✓.
- Spec §8 pipeline: bridge emits `market.snapshot.v1` → orchestrator emits `pipeline.status.v1` stage `fincept` ✓ (orchestrator already maps it, Phase 1).
- Deferred: real news/sentiment source and FRED macro (Phase 10 / later), real Fincept embedded-Python surface integration (revisit if/when available), egress allow-list enforcement (Phase 6+ security hardening).
