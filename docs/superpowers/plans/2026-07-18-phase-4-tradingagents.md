# Harmony OS Phase 4 — TradingAgents Adapter Plan

> REQUIRED SUB-SKILL: superpowers:subagent-driven-development or executing-plans.

**Goal:** A Harmony-side `tradingagents` adapter that consumes `market.snapshot.v1` and produces `trade.recommendation.v1` — the pipeline's second stage — without rewriting the upstream TradingAgents repo.

**Architecture:** Same shape as fincept-bridge. A `RecommendationEngine` protocol decouples the adapter from any implementation. `DemoEngine` derives a recommendation from the snapshot's indicators/regime (offline, deterministic, default). `TradingAgentsEngine` is the real path: it hands the snapshot to the pinned `TauricResearch/TradingAgents` service configured from the active AI provider profile, and maps its decision back — wired here, fully activated in Phase 7 (AI Provider Gateway). The adapter runs on `harmony_core.StageWorker`, so correlation ids thread through.

**Constraints:** Never import upstream internals; talk only via events/APIs. Demo default so the stack runs offline. mypy strict + ruff; TDD; no network in tests.

### Task 1 — Engine abstraction + DemoEngine
`services/tradingagents/tradingagents_adapter/engine.py`; test `test_engine.py`.
`Recommendation` dataclass; `RecommendationEngine(Protocol)` with `name` + `async analyze(snapshot: MarketSnapshotV1) -> Recommendation | None`. `DemoEngine`: risk-on + rsi<70 → LONG; risk-off + rsi>30 → SHORT; else None (no trade). Confidence from EMA spread magnitude (clamped 0.5–0.95). Entry=price, stop/target from a fixed ATR-proxy (% of price), 3R target.

### Task 2 — Adapter service (StageWorker) + config
`config.py`, `main.py`, `pyproject.toml`, `__init__.py`; test `test_adapter.py`. Consumes `market.snapshot.v1`, builds `trade.recommendation.v1` via engine, publishes. `no-trade` (engine returns None) → nothing published. Config: `engine` (demo|tradingagents), redis, heartbeat.

### Task 3 — Real engine stub + Dockerfile + compose
`TradingAgentsEngine` documented; Dockerfile; compose `tradingagents` service (demo default). Live-verify: snapshot → recommendation → orchestrator `pipeline.status.v1` stage `tradingagents`.

## Self-Review
Spec §8 second stage ✓, §3b provider propagation seam present (Phase 7 finishes hot-switch) ✓, upstream not rewritten ✓. Deferred: real TradingAgents LangGraph invocation + debate view (needs keys; Phase 7/9).
