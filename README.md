# Harmony OS

A **lightweight orchestration platform** that integrates three upstream trading
projects into one seamless, institutional-grade trading workspace:

| Layer | Owner | Responsibility |
|---|---|---|
| Market Intelligence | [Fincept Terminal](https://github.com/Fincept-Corporation/FinceptTerminal) | Data, charts, news, indicators, portfolio analytics, economic calendar |
| Multi-Agent Research | [TradingAgents](https://github.com/TauricResearch/TradingAgents) | Macro / technical / sentiment / risk agents, debate, consensus, confidence |
| Strategy & Automation | [Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) | Rule validation, position sizing, trade plans, automation |
| Everything else | **Harmony OS** | UI, auth, orchestration, risk gate, broker gateway, journaling, notifications, updates |

Harmony OS is **not** a replacement for any of these projects. It never rewrites
or forks them; each runs as its own pinned Docker service and communicates only
through versioned JSON events on Redis Streams. The Harmony Risk Engine is the
final authority — nothing reaches a broker without passing it, in any mode.

Full specification: [docs/SPEC.md](docs/SPEC.md) · Build phases: [ROADMAP.md](ROADMAP.md)

## Quick start

```bash
cp .env.example .env      # secrets are generated on first boot, never committed
docker compose up -d
# open https://localhost:8443  (self-signed cert on first boot; expect a warning)
```

Then create the sole Owner account and sign in:

```bash
# bootstrap works exactly once — the first account is the Owner
curl -k -X POST https://localhost:8443/api/v1/auth/bootstrap \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"a-strong-password"}'
```

TLS terminates at Nginx (self-signed for localhost; swap in a real cert for
anything exposed). JWT signing keys and the vault key are generated into a
private `secrets` volume on first boot — never committed, never in env files.

## The trading pipeline

Every service communicates only through versioned JSON events on Redis Streams:

```
fincept-bridge → tradingagents → vibetrading → risk-engine → broker-gateway → journal
 market.snapshot   recommendation    plan          approved/rejected  executed
```

The **orchestrator** observes each stage and emits `pipeline.status.v1` (drives
the live pipeline view). The **Risk Engine** is the final authority — nothing
reaches a broker without passing it, in any mode. Upstream engines (TradingAgents,
Vibe-Trading) run offline "demo" engines by default and switch to the real pinned
services once an AI provider profile is configured.

## Repository layout

```
packages/harmony_core/    event envelope, payload schemas, registry, Redis Streams bus, StageWorker
services/api/             FastAPI gateway/BFF: auth, RBAC, MFA, vault, AI gateway, updates, journal, risk
services/orchestrator/    observes the pipeline, emits pipeline.status events
services/fincept-bridge/  market.snapshot.v1 producer (synthetic/yahoo providers)
services/tradingagents/   trade.recommendation.v1 adapter (demo + real engine)
services/vibetrading/     trade.plan.v1 adapter with position sizing
services/risk-engine/     final risk gate + kill switch
services/broker-gateway/  BrokerAdapter plugin interface + paper adapter → trade.executed.v1
frontend/                 Next.js Mission Control + System pages (live data)
infra/nginx/              sole public entry point (TLS)
scripts/                  backup / restore
docs/                     events registry, ASVS L2 checklist, runbook, fincept-gui, phase plans
```

## Documentation

- [ROADMAP.md](ROADMAP.md) — phased build status
- [docs/events/README.md](docs/events/README.md) — event schema registry
- [docs/runbook.md](docs/runbook.md) — operator runbook
- [docs/security-asvs-l2.md](docs/security-asvs-l2.md) — OWASP ASVS L2 checklist
- [docs/fincept-gui.md](docs/fincept-gui.md) — optional Fincept Workspace profile

## Development

```bash
make venv     # local virtualenv with all python packages (editable) + dev deps
make test     # pytest across packages and services
make lint     # ruff + mypy (strict)
make up       # docker compose up -d --build
make down     # docker compose down
```

## License compliance (hard requirement)

This system is for **personal, single-user use**, which is within Fincept
Terminal's free AGPL-3.0 scope. This build must **not** be repackaged,
white-labeled, rebranded, or offered commercially or as a hosted service —
neither Fincept Terminal alone nor the combined system — without a Fincept
commercial license. Fincept trademarks must not be stripped or replaced.

Upstream licenses: Fincept Terminal AGPL-3.0 (+ commercial for business use),
TradingAgents Apache-2.0, Vibe-Trading MIT. All three are consumed as pinned,
unmodified Docker services.

## Trading disclaimer

Harmony OS is personal tooling, not financial advice. Demo mode first, always.
