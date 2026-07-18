# Harmony OS — Operator Runbook

Personal, single-user operation. Everything runs under Docker Compose on one
machine. Only Nginx is exposed (127.0.0.1:8443 HTTPS, :8080 → 301 HTTPS).

## Start / stop

```bash
cp .env.example .env          # first time only
docker compose up -d --build  # start (or: make up)
docker compose ps             # health of every service
docker compose down           # stop (data persists in named volumes)
docker compose logs -f api    # tail a service
```

First run: open https://localhost:8443, accept the self-signed cert, and create
the Owner account (the bootstrap is one-shot).

## Services & the pipeline

`nginx → frontend / api`, and the event pipeline on Redis Streams:

```
fincept-bridge → tradingagents → vibetrading → risk-engine → broker-gateway
 market.snapshot  recommendation    plan           approved/rejected  executed
```

The **orchestrator** observes every stage and emits `pipeline.status.v1`. The
**api** also runs a background journal consumer persisting executed trades.

## Common tasks

| Task | How |
|------|-----|
| Switch AI provider | System page → activate a profile (or `POST /v1/ai/profiles/{id}/activate`). Takes effect next pipeline run. |
| Add a broker/API key | `POST /v1/vault/keys` (Owner). Stored AES-256-GCM, write-only. |
| Engage kill switch | `POST /v1/risk/kill-switch` (Owner + fresh MFA). Risk engine then rejects every plan. Clear with `DELETE`. |
| Check for updates | System page, or `GET /v1/system/updates`. Apply with `POST /v1/system/updates/{repo}/apply`. |
| Change data source | set `HARMONY_PROVIDER=yahoo` (or `synthetic`) for fincept-bridge; recreate it. |
| Backup | `scripts/backup.sh` (Postgres + secrets/certs). Restore: `scripts/restore.sh <dir>`. |

## Health & triage

- All services have healthchecks; `docker compose ps` shows `(healthy)`.
- A crash-looping service: `docker compose logs <svc> --tail=50`.
- Pipeline stalled? Check `redis` is healthy and `orchestrator` is consuming;
  events live in the `harmony.events` stream (`docker compose exec redis
  redis-cli XLEN harmony.events`).
- The event bus retries transient Redis errors; a Redis restart is survivable.

## Modes

Demo is the default and uses the exact same pipeline, risk engine, sizing, and
journal as live — only the broker adapter differs. Switching to Live requires a
live `BrokerAdapter` plugin, re-authentication, and MFA step-up (spec §5).

## Upgrades

Updates are health-gated: build → smoke test → swap → healthcheck → auto
rollback, keeping the last 2 known-good images per upstream. Because services
talk only via versioned events, one upstream updating cannot break another; a
breaking event-schema change blocks the deploy until a Harmony adapter is ready.
