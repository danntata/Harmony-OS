# Harmony OS — Build Roadmap

The master specification lives in the Obsidian note "Harmony OS.md" (mirrored at
`docs/SPEC.md`). It spans many subsystems, so the build is phased. Each phase
produces working, testable software on its own and has (or will get) its own
implementation plan under `docs/superpowers/plans/`.

| Phase | Name | Delivers | Status |
|-------|------|----------|--------|
| 1 | Foundation | Repo, shared `harmony-core` package (event envelope, schemas, registry, Redis Streams bus), API service (health, recent events, WS stream), Orchestrator service (consumer loop, pipeline status), frontend shell (Mission Control skeleton in the design language), Docker Compose core profile, CI | **In progress** |
| 2 | Auth & Security baseline | JWT + refresh rotation, Argon2id, roles (Owner/Trader/Viewer), MFA (TOTP), encrypted API-key vault, Nginx TLS + security headers, rate limiting, audit log | **Done** 2026-07-18 |
| 3 | Fincept Bridge | Headless `fincept-bridge` service producing `market.snapshot.v1` from upstream providers (Yahoo, FRED, etc.); graceful degradation rules; optional `--profile fincept-gui` (Xvfb + noVNC) | **Done** 2026-07-18 |
| 4 | TradingAgents integration | Pinned TradingAgents image, provider-profile propagation into its config, `trade.recommendation.v1` adapter, TradingAgents Console workspace | **Done** 2026-07-18 |
| 5 | Vibe-Trading integration | Pinned Vibe-Trading image, settings propagation, `trade.plan.v1` adapter, Vibe Trading Studio embed | **Done** 2026-07-18 |
| 6 | Risk Engine & Broker Gateway | Final-gate risk engine (loss limits, drawdown, exposure, heat, kill switch), `BrokerAdapter` plugin interface, paper/demo adapter first, Demo/Live parity + MFA step-up | **Done** 2026-07-18 |
| 7 | AI Provider Gateway | Provider profiles in Postgres, key vault refs, per-role routing (deep/quick), propagation to services, fallback chain, cost & usage panel | **Done** 2026-07-18 |
| 8 | Update Orchestrator | Pinned-version tracking, GitHub Releases checks, changelog rendering, health-gated deploys, automatic rollback, System page | **Done** 2026-07-18 (System page UI in Phase 9) |
| 9 | Mission Control UI buildout | Four-panel dashboard, live pipeline view, Explain This Trade, workspaces, full design language | **Done** 2026-07-18 (core; deeper workspace embeds + Explain-This-Trade tracked in Phase 10) |
| 10 | Features & polish | Journal, performance analytics, strategy library, prompt-to-strategy, notifications, watchlists, calendar, backup/restore, runbook, ASVS L2 checklist | **Core done** 2026-07-18 — trading journal (auto-capture + summary), backup/restore, ASVS L2 checklist, runbook, README. Remaining §11 grab-bag (deep analytics, strategy library, prompt-to-strategy, notifications, watchlists, calendar, trade replay) and deep workspace embeds (noVNC Fincept, TradingAgents Console, Vibe Studio) are follow-ups — several need the real upstream services/keys. |

## Hard rules carried through every phase

- Never rewrite or fork the three upstream repos; integrate via versioned JSON
  events over Redis Streams only.
- Pinned upstream versions, never `latest`.
- Single-machine budget: whole stack ≤ 6 GB RAM (excl. local LLM), Docker
  Compose only, no Kubernetes.
- Fincept AGPL compliance: personal single-user use only; no repackaging,
  white-labeling, or hosted offering; trademarks intact (see README).
- Harmony Risk Engine is the final authority before any broker in every mode.
