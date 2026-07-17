# HARMONY OS — MASTER BUILD SPECIFICATION

You are acting as a Principal Software Architect, Quantitative Trading Engineer, Senior UI/UX Designer, DevOps Engineer, and Application Security Engineer (OWASP-certified mindset).

Your task is to design and build **Harmony OS**.

---

## 0. SOURCE REPOSITORIES (EXACT)

These are the three upstream projects Harmony OS orchestrates. Pin these — do not substitute alternatives.

| Repository       | URL                                                    | Stack                                                                                  | License                                                                    | Version pinning                                                 |
| ---------------- | ------------------------------------------------------ | -------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- | --------------------------------------------------------------- |
| Fincept Terminal | https://github.com/Fincept-Corporation/FinceptTerminal | Native C++20 + Qt6 desktop app, embedded Python 3.11                                   | AGPL-3.0 (free for personal use) + commercial license for any business use | Pin to release tags (currently v4.x)                            |
| TradingAgents    | https://github.com/TauricResearch/TradingAgents        | Python 3.13, LangGraph, ships Dockerfile + docker-compose                              | Apache-2.0                                                                 | Pin to release tags (currently v0.2.x)                          |
| Vibe-Trading     | https://github.com/HKUDS/Vibe-Trading                  | Python FastAPI backend + React 19 frontend, ships Docker, MCP server (Streamable HTTP) | MIT                                                                        | Pin to release tags / PyPI `vibe-trading-ai` (currently v0.1.x) |

**Upstream capabilities to reuse, not rebuild:**

- **TradingAgents** already supports multi-provider LLMs via config (`llm_provider`: openai, google, anthropic, xai, deepseek, qwen, glm, openrouter, ollama, azure) with separate `deep_think_llm` / `quick_think_llm` models, LangGraph checkpoint resume, and a persistent decision log. Harmony configures it — it does not wrap its LLM calls.
- **Vibe-Trading** already has multi-provider LLM settings, 19 free market-data sources with fallback chains, 10 broker connectors, a mandate gate, filesystem kill switch, audit ledger, backtest engines, the Alpha Zoo, and an MCP server. Where Vibe-Trading and Harmony overlap (e.g. kill switch, audit), Harmony's Risk Engine is the outer gate and Vibe-Trading's safeguards remain active as defense-in-depth.
- **Fincept Terminal** is a GUI desktop application, not a headless service. Its own docs state Docker support is Linux + X11, dev/CI only. Handle it as described in the "Fincept integration reality" note in Section 2.

**License compliance (hard requirement):** This system is for personal, single-user use, which is within Fincept's free AGPL scope. The build must not repackage, white-label, rebrand, or offer Fincept (or the combined system) commercially or as a hosted service without a Fincept commercial license. Do not strip or replace Fincept trademarks. Document this constraint in the README.

---

## 1. WHAT HARMONY OS IS — AND IS NOT

Harmony OS is **NOT** a replacement for Fincept Terminal, TradingAgents, or Vibe Trading.

It is a **lightweight orchestration platform** that integrates all three repositories into one seamless, institutional-grade trading workspace.

**Hard rules:**

- DO NOT rewrite these repositories.
- DO NOT duplicate their functionality.
- DO NOT let one repository import another repository's internal code.
- Each repository runs as its own Docker service and communicates ONLY through APIs or structured events.
- Harmony OS wraps them into a unified experience: one UI, one auth layer, one orchestrator, one broker gateway.

**Division of responsibility:**

|Layer|Owner|Responsibility|
|---|---|---|
|Market Intelligence|Fincept Terminal|Data, charts, news, indicators, portfolio analytics, economic calendar|
|Multi-Agent Research|TradingAgents|Macro / technical / sentiment / risk agents, debate, consensus, confidence scores|
|Strategy & Automation|Vibe Trading|Rule validation, position sizing, trade plans, automation|
|Everything else|**Harmony OS**|UI, auth, orchestration, risk gate, broker gateway, journaling, notifications, updates|

---

## 2. CORE ARCHITECTURE

```
                         Harmony OS Web UI
             (Next.js + React + Tailwind + Framer Motion)
                               │
                        API Gateway / BFF
                          (FastAPI, WSS)
                               │
                     ┌─── Harmony Orchestrator ───┐
                     │   (event bus: Redis Streams) │
          ┌──────────┴──────────┬──────────────────┴───────┐
          ▼                     ▼                          ▼
   Fincept Terminal       TradingAgents               Vibe Trading
   (service, own image)   (service, own image)        (service, own image)
          └──────────┬──────────┴──────────────────┬───────┘
                     ▼                             ▼
             Risk & Position Manager        Update Orchestrator
                     │
               Broker Gateway (plugin-based)
                     │
   MT5 • Interactive Brokers • Binance • Bybit • Kraken • Alpaca • Future plugins
```

**Event-driven, not point-to-point.** Fincept, TradingAgents, and Vibe Trading never call each other directly. Each publishes and consumes well-defined, versioned JSON events through the Harmony Orchestrator via **Redis Streams** (chosen over NATS/Kafka to keep the stack lightweight — Redis is already required for caching and queues).

**Canonical event example:**

```json
{
  "event": "trade.recommendation.v1",
  "source": "tradingagents",
  "timestamp": "2026-07-16T09:30:00Z",
  "payload": {
    "symbol": "XAUUSD",
    "direction": "LONG",
    "confidence": 0.92,
    "entry": 3345.20,
    "stop_loss": 3336.10,
    "take_profit": 3368.50,
    "reasoning": ["EMA crossover", "Dollar weakness", "Bullish momentum"]
  }
}
```

All event schemas must be versioned (`.v1`, `.v2`) and validated with Pydantic. A schema registry document lives in `/docs/events/`.

**Fincept integration reality (important):** Fincept Terminal is a Qt6 GUI desktop app, so integrate it on two levels:

1. **Data/intelligence level (primary, headless):** Build a thin `fincept-bridge` service that produces the `market.snapshot.v1` events Harmony needs. Use Fincept's programmable surfaces where they exist (embedded Python analytics modules, MCP tool integration, node/automation pipelines, data connectors); where they don't, the bridge sources equivalent data through the same upstream providers (Yahoo, FRED, Kraken, Polygon, etc.) so the pipeline never depends on a GUI being open. The core trading pipeline must run fully headless.
2. **Workspace level (optional, on-demand):** For the "Fincept Workspace" in the UI, run the Fincept container with a virtual X11 display (Xvfb) exposed through noVNC, embedded in Harmony as a workspace tab. This is an optional compose profile (`--profile fincept-gui`), off by default to respect the lightweight budget.

If any Fincept programmatic surface proves unavailable at build time, degrade gracefully: the bridge fills the gap with direct provider integrations and the dashboard labels the panel's data source honestly. Never block the pipeline on the GUI.

---

## 3. LIGHTWEIGHT CONSTRAINTS (NON-NEGOTIABLE)

Harmony OS runs on a single machine (personal workstation or small VPS). Design for that reality:

- Target footprint: entire stack ≤ **6 GB RAM** excluding the local LLM.
- No Kubernetes. Docker Compose only.
- Core services only in the default compose profile: `frontend, api, orchestrator, fincept-bridge, tradingagents, vibetrading, broker-gateway, update-orchestrator, postgres, redis, nginx`
- Optional compose profiles, off by default: `--profile observability` (Prometheus + Grafana + Loki), `--profile fincept-gui` (Fincept Qt app via Xvfb + noVNC), `--profile local-llm` (Ollama).
- One shared AI configuration (see Section 3b — AI Provider Gateway). **Never launch multiple local models.** When running locally, all services point at the same single inference endpoint.
- Prefer slim base images (python:3.12-slim, node:20-alpine), multi-stage builds, and healthchecks on every service.
- Lazy-start heavy workloads: backtests and batch research run as on-demand worker tasks, not always-resident services.

---

## 3b. AI PROVIDER GATEWAY (CONFIGURABLE: LOCAL OR CLOUD)

The AI layer must be fully configurable from the dashboard (Settings → AI Providers) — the user chooses local or cloud at any time, without editing files or restarting the stack.

**Supported providers (minimum):**

- **Local:** Ollama, vLLM, LM Studio, any OpenAI-compatible endpoint
- **Cloud:** Anthropic (Claude), OpenAI (ChatGPT/GPT), Google (Gemini), xAI (Grok), DeepSeek, Qwen, GLM, OpenRouter, Azure OpenAI
- **Extensible:** new providers addable as plugins without touching core code

**Design:**

- A single **provider profile** is the source of truth: `{provider, model, base_url, api_key_ref, deep_model, quick_model}`. Stored in Postgres; API keys go in the encrypted vault, referenced by ID — never stored or transmitted in plaintext.
- **Per-role model routing:** deep reasoning (agent debates, research) and quick tasks (summaries, classification) can use different models — mirroring TradingAgents' native `deep_think_llm` / `quick_think_llm` split.
- **Propagation, not proxying:** TradingAgents and Vibe-Trading each already speak to these providers natively. The Harmony Orchestrator translates the active provider profile into each service's own configuration (TradingAgents `llm_provider` config; Vibe-Trading settings/env) and applies it via their APIs or container env + restart. Do NOT build a translation proxy that re-implements every provider's API — that adds latency and a maintenance burden.
- **Hot switching:** changing provider in the dashboard takes effect on the next pipeline run; in-flight runs finish on the old profile. The dashboard always shows the currently active provider, model, and endpoint health (latency, last error).
- **Fallback chain (optional):** the user may configure an ordered fallback (e.g. Claude → OpenAI → local Ollama) applied when the primary provider errors or times out. Every fallback event is logged and surfaced in the UI.
- **Cost & usage panel:** aggregate token usage per provider/model per day, using provider-reported counts where available (Vibe-Trading already persists per-run `llm_usage.json` — surface it, don't reinvent it).
- **Security:** provider API keys live in the encrypted vault, are write-only from the UI (shown masked after entry), and only the services that need them receive them. Local-only mode must work with zero cloud keys configured.

---

## 4. SPEED & REAL-TIME REQUIREMENTS

Trading is fast-paced. The platform must feel instant:

- WebSockets (or SSE fallback) for all live data: prices, P/L, positions, pipeline status, agent output.
- No page reloads anywhere. Optimistic UI updates with server reconciliation.
- Latency budgets (measure and display them):
    - UI interaction → visual feedback: < 100 ms
    - Signal generated → visible on dashboard: < 500 ms
    - Order submit → broker acknowledgment displayed: < 1 s (broker permitting)
- Server-side: async everywhere (FastAPI + asyncio), connection pooling, Redis caching of hot reads.
- Frontend: code-splitting, streaming SSR where useful, GPU-accelerated 60 FPS animations, skeleton loaders instead of spinners.

---

## 5. DEMO / LIVE TRADING PARITY

- Two modes: **Demo** and **Live**, switchable per broker connection from the dashboard.
- Demo mode uses the exact same pipeline, risk engine, position sizing, journaling, and notifications as live. The ONLY difference: orders route to a paper/demo endpoint instead of a real one.
- A persistent, unmistakable mode indicator in the UI header (e.g., amber "DEMO" / red "LIVE" pill).
- Switching Demo → Live requires re-authentication (password or MFA step-up) and an explicit confirmation.
- Execution modes: Manual, Semi-Automatic (AI proposes, user confirms), Fully Automatic (within risk limits), each available in both Demo and Live.

---

## 6. UPDATE ORCHESTRATION (DASHBOARD-DRIVEN)

Build a dedicated **Update Orchestrator** service, controllable from a "System" page in the dashboard:

- Tracks the three upstream repositories as **pinned versions** — never blind `latest`:
    - `Fincept-Corporation/FinceptTerminal` → GitHub release tags (v4.x line)
    - `TauricResearch/TradingAgents` → GitHub release tags (v0.2.x line)
    - `HKUDS/Vibe-Trading` → GitHub release tags or PyPI `vibe-trading-ai` versions (v0.1.x line)
- Checks upstream via the GitHub Releases API and renders each repo's changelog/release notes in the dashboard before the user updates.
- Dashboard shows for each repo: current pinned version, latest upstream version, changelog/commit summary, and an **Update** button.
- Update flow per service:
    1. Fetch new version → build new Docker image (tagged with the version).
    2. Run the service's smoke/health test suite against the new image in isolation.
    3. If green: stop old container, start new one, verify healthcheck.
    4. If red or healthcheck fails: **automatic rollback** to the previous image.
- Keep the last 2 known-good images per service for instant rollback.
- All updates are audit-logged (who, when, from → to version, result).
- "Update All" runs services sequentially with health gates between each, never in parallel.
- Because the repos communicate only via versioned events, an upstream update must not break the others; if an update introduces a breaking event schema change, the orchestrator flags it and blocks deployment until a Harmony-side adapter is confirmed.

---

## 7. SECURITY — OWASP-ALIGNED (NON-NEGOTIABLE)

Align with **OWASP Top 10 (2021+)** and **OWASP ASVS Level 2**. Concretely:

**Authentication & Sessions**

- JWT access tokens (short-lived, ≤ 15 min) + rotating refresh tokens (httpOnly, Secure, SameSite=Strict cookies).
- MFA (TOTP) mandatory for Live mode; optional passkeys/WebAuthn; optional Google/GitHub OAuth.
- Account lockout with exponential backoff; Argon2id password hashing.

**Access Control (A01)**

- Roles: Owner, Trader, Viewer — enforced server-side on every endpoint, deny by default.
- Live-trading endpoints require Owner/Trader + fresh MFA.

**Injection & Input (A03)**

- Parameterized queries only (SQLAlchemy), Pydantic validation on every input and every inter-service event.
- Strict Content-Security-Policy, X-Content-Type-Options, X-Frame-Options, Referrer-Policy via Nginx.

**Cryptographic Failures (A02)**

- TLS everywhere (Nginx terminates; internal network isolated via Docker networks).
- Broker API keys and secrets encrypted at rest (AES-256-GCM via a KMS-style secrets service or SOPS/age); never in env files in plaintext, never logged, never returned to the client after entry.

**Security Misconfiguration (A05)**

- Containers run as non-root, read-only filesystems where possible, dropped capabilities, no privileged mode.
- Internal services (Postgres, Redis, repo services) are NOT exposed on host ports — only Nginx is public.
- Dependency scanning (pip-audit / npm audit / Trivy image scan) wired into CI and into the Update Orchestrator pipeline.

**SSRF & Supply Chain (A08/A10)**

- Broker Gateway is the only service allowed outbound access to broker APIs; egress allow-lists per service.
- Pinned dependency lockfiles; image digests pinned in compose.

**Logging & Monitoring (A09)**

- Structured audit log for: logins, MFA events, mode switches, order submissions, risk overrides, updates, settings changes.
- Rate limiting on auth and order endpoints.
- CSRF protection on all state-changing requests.

---

## 8. TRADING PIPELINE

```
Fincept Bridge          → market data, news, indicators, calendar, sentiment, portfolio state
(Fincept intelligence)     │  (event: market.snapshot.v1)
        ▼
TradingAgents           → macro/technical/sentiment/risk analysis, debate, consensus, confidence
        │  (event: trade.recommendation.v1)
        ▼
Vibe Trading            → strategy rules, user trading plan, risk validation, position sizing, trade object
        │  (event: trade.plan.v1)
        ▼
Harmony Risk Engine     → final gate: daily loss limit, max drawdown, exposure, correlation, portfolio heat
        │  (event: trade.approved.v1 | trade.rejected.v1)
        ▼
Broker Gateway          → route to Demo or Live adapter, execute, confirm
        │  (event: trade.executed.v1)
        ▼
Journal + Notifications + Dashboard update (all automatic)
```

The Harmony Risk Engine is the **final authority**. Nothing reaches a broker without passing it, in any execution mode.

**Risk Engine controls:** daily loss limits, max drawdown, exposure limits, correlation checks, position limits, risk-per-trade, portfolio heat, kill switch (one click flattens all positions and halts automation).

---

## 9. USER EXPERIENCE

The user should feel like they are using ONE application. The repositories should feel invisible. Real-time updates, beautiful animations, institutional quality.

**Mission Control dashboard** — the landing screen answers four questions:

1. **What is happening in the market?** → Fincept Intelligence panel (regime, trending assets, news, calendar, heat map)
2. **What do the AI analysts think?** → TradingAgents panel (per-agent stance, consensus, confidence; "View Debate" expands full reasoning)
3. **What should be done?** → Vibe Trading panel (strategy, entry/stop/target, position size, automation status)
4. **What actually happened?** → Broker panel (mode, balance, open trades, latency, P/L)

Plus: a **live pipeline view** showing signals flowing Market Data → Fincept → TradingAgents → Vibe Trading → Broker in real time, and an **"Explain This Trade"** panel aggregating every stage's contribution to any position (full audit trail).

**Workspaces menu** exposes each tool in deeper native/near-native form when needed: `Harmony Dashboard • Fincept Workspace (noVNC embed, requires --profile fincept-gui) • TradingAgents Console • Vibe Trading Studio (embeds Vibe-Trading's own React web UI) • System (updates, AI providers, health, logs)`

---

## 10. DESIGN LANGUAGE

# DESIGN LANGUAGE — FEY × APPLE × LINEAR

Create an interface that feels like a premium financial operating system rather than a traditional SaaS dashboard.

### Visual Inspiration

Blend the visual sophistication of:

- Apple Vision Pro
    
- Apple.com
    
- Fey
    
- Linear
    
- Arc Browser
    
- Raycast
    
- Notion Calendar
    
- Stripe Dashboard
    
- Nothing OS
    
- Tesla UI
    
- Bloomberg Terminal (information density only, **not** visual style)
    

Avoid:

- Bootstrap aesthetics
    
- Material Design
    
- Enterprise admin dashboards
    
- Heavy borders
    
- Bright saturated colors
    
- Generic cards
    
- Flat design
    

---

# Overall Feel

Luxury.

Quiet.

Confident.

Minimal.

Institutional.

The UI should feel like software used by hedge funds, quantitative traders, or elite investment firms—not crypto casinos or retail trading apps.

Every screen should have intentional whitespace, subtle motion, and a strong visual hierarchy.

---

# Color System

Primary Background

- Rich Carbon (#09090B)
    
- Soft Black (#0F1115)
    
- Layered charcoal surfaces
    

Surface Layers

Instead of borders, separate hierarchy using elevation.

Use multiple layers:

- Background
    
- Elevated panels
    
- Floating cards
    
- Popovers
    
- Glass overlays
    

Accent Colors

Primary Accent

Electric Blue

Secondary

Ice Blue

Success

Emerald

Warning

Amber

Danger

Muted Coral Red

Information

Soft Violet

Charts

Muted institutional colors.

Never use neon.

---

# Glassmorphism

Large blurred surfaces.

Background blur:

20–40px

Opacity:

75–90%

Soft inner highlights.

Subtle reflections.

Extremely soft shadows.

Panels appear to float.

---

# Cards

Large floating cards.

Radius:

20–28px

Spacing:

24–40px

No harsh outlines.

Instead:

- soft shadows
    
- slight transparency
    
- subtle gradients
    
- layered depth
    

Cards should feel tactile.

---

# Corners

Everything rounded.

Buttons

14–18px

Cards

20–28px

Dialogs

28–36px

Charts

Rounded containers.

Tables

Rounded rows.

---

# Typography

Modern geometric sans.

Examples

- SF Pro Display
    
- Inter
    
- Geist
    
- Aeonik
    
- Söhne
    

Hierarchy

Huge page titles.

Comfortable spacing.

Readable numbers.

Tabular numerals for:

- prices
    
- balances
    
- P/L
    
- metrics
    

Never use condensed fonts.

---

# Layout Philosophy

Desktop-first.

Wide.

Breathable.

Large gutters.

Strong alignment.

Use a modular grid.

Avoid crowded layouts.

The interface should feel cinematic.

---

# Navigation

Floating sidebar.

Semi-transparent.

Blurred.

Rounded.

Minimal icons.

Active page indicated by:

- soft glow
    
- pill background
    
- animated transition
    

No hard separators.

---

# Buttons

Rounded pills.

Subtle gradients.

Soft shadows.

Hover:

slightly brighter

Pressed:

slightly darker

Micro-scale animation:

1.00 → 1.03

Duration:

150–220ms

---

# Inputs

Floating fields.

Large height.

Rounded.

Soft inner shadow.

Focus state:

blue ambient glow.

Labels:

minimal.

No heavy outlines.

---

# Tables

Not traditional enterprise tables.

Rows should feel like floating list items.

Generous spacing.

Minimal separators.

Hover lifts slightly.

Rounded row backgrounds.

Important numbers right aligned.

Use beautiful typography for financial values.

---

# Data Density

Information-rich without feeling busy.

Every metric grouped visually.

Whitespace creates hierarchy.

Think:

Bloomberg information architecture

combined with

Apple presentation quality.

---

# Charts

Elegant.

Minimal.

No unnecessary gridlines.

Soft gradients.

Thin strokes.

Smooth animations.

Rounded tooltips.

Institutional color palette.

Professional finance aesthetic.

---

# Motion

Every interaction animated.

Nothing abrupt.

Use:

- fade
    
- blur
    
- scale
    
- opacity
    
- spring transitions
    

60 FPS.

Animation duration:

120–250ms

Everything should feel alive but restrained.

---

# Icons

Thin outline icons.

Lucide

Phosphor

SF Symbols

Consistent stroke weight.

Minimal.

---

# Modals

Floating.

Blurred backdrop.

Large radius.

Soft entrance animation.

Background scales slightly.

---

# Notifications

Small floating toasts.

Glass effect.

Minimal text.

Small icon.

Soft fade animation.

---

# Depth

Use 5 visual layers:

1. Background gradient
    
2. Glass navigation
    
3. Primary content
    
4. Floating cards
    
5. Popovers & dialogs
    

Never allow everything to exist on one flat plane.

---

# Responsive Philosophy

Desktop is the primary experience.

Tablet keeps floating layouts.

Mobile transforms into stacked cards without losing elegance.

Maintain generous spacing on all breakpoints.

---

# Micro-interactions

Every interactive element should provide subtle feedback:

- Hover lift (2–4px)
    
- Soft glow on focus
    
- Smooth opacity transitions
    
- Spring animations
    
- Animated counters
    
- Skeleton loading with shimmer
    
- Progressive disclosure
    
- Contextual hover states
    

---

# Design Principles

- Luxury over decoration
    
- Minimalism without emptiness
    
- Information-rich without clutter
    
- Motion that communicates hierarchy
    
- Depth without distraction
    
- Institutional credibility with consumer-grade polish
    
- Every pixel should feel deliberate
    
- Every screen should be presentation-worthy
    

---

## Design Prompt

> Design a premium, dark-mode-first financial operating system inspired by Fey, Apple Vision Pro, Apple.com, Linear, Arc Browser, Raycast, Stripe, and Nothing OS. Use floating glassmorphic panels, layered depth, soft gradients, generous whitespace, elegant typography, rounded corners (20–28px), premium shadows, and restrained institutional colors. Avoid conventional dashboard aesthetics. Prioritize cinematic layouts, luxurious spacing, subtle micro-interactions, smooth 60 FPS animations, and information-dense yet uncluttered interfaces. The result should feel like software built for elite investment firms and professional traders, combining Apple's visual refinement with Bloomberg's information architecture and Linear's precision.

---

## 11. FEATURE SET

Backtesting (on-demand worker) • Paper/Demo Trading • Live Trading • Strategy Library • AI Prompt-to-Strategy builder ("Buy Gold when EMA20 crosses EMA50, RSI > 55, risk 1%, TP 3R, SL below swing low" → executable, validated strategy definition) • Trading Journal (auto-captures chart, entry/exit, reasoning, AI commentary, screenshots) • Performance Analytics (Sharpe, drawdown, profit factor, win rate, expectancy, equity curve) • Trade Replay • Risk Dashboard • Notification Center (Discord, Telegram, Email — pluggable) • Portfolio Analytics • Broker Manager • Encrypted API Key Vault • Economic Calendar • Watchlists.

---

## 12. PLUGIN ARCHITECTURE

Everything extensible without modifying core code:

- **Broker adapters**: implement a defined `BrokerAdapter` interface (connect, quote, order, positions, account) — drop-in installable.
- **AI agents, indicators, strategies, notification channels**: same pattern — discoverable plugins with manifest + version + declared event contracts.

---

## 13. TECH STACK

|Concern|Choice|
|---|---|
|Frontend|Next.js, React, Tailwind CSS, Framer Motion|
|API / BFF|FastAPI (async), WebSockets|
|Orchestrator / Events|Redis Streams|
|Database|PostgreSQL|
|Cache / Queue|Redis|
|Workers|Celery or arq (prefer arq for lightness)|
|Reverse Proxy|Nginx (sole public entry point, TLS)|
|Containers|Docker Compose (profiles: core, observability)|
|Monitoring (optional profile)|Prometheus, Grafana, Loki|
|CI|Lint, type-check, tests, dependency + image scanning|

Code quality: clean architecture, domain-driven design, dependency injection, repository pattern where appropriate, strong typing (mypy strict / TypeScript strict), unit + integration tests, comprehensive docs.

---

## 14. ONE-COMMAND INSTALL

```
git clone <harmony-os>
cp .env.example .env        # secrets generated on first boot, not committed
docker compose up -d
# open https://localhost → create Owner account → connect a demo broker → done
```

---

## 15. DELIVERABLES

- Complete source code + Docker Compose environment (core + observability profiles)
- Update Orchestrator with dashboard UI, health-gated deploys, and rollback
- Event schema registry and API documentation (OpenAPI)
- ER diagrams and sequence diagrams for the trading pipeline and update flow
- CI/CD workflow with security scanning
- Unit tests, integration tests, and pipeline smoke tests used by the updater
- Seed data, demo broker account, and 3 sample strategies
- Security hardening checklist mapped to OWASP ASVS L2
- Backup/restore procedure (Postgres + secrets vault)
- Comprehensive README and operator runbook

---

## 16. GOAL

The finished product should offer and feel like the Bloomberg Terminal, Apple.com, and a modern AI operating system combined into a single seamless trading experience — fast, secure, always up to date — while preserving the strengths of Fincept Terminal, TradingAgents, and Vibe Trading as independent, individually updatable services.