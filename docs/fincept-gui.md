# Optional Fincept Workspace (GUI) — `--profile fincept-gui`

Harmony OS integrates Fincept Terminal on **two levels** (see spec §2, "Fincept
integration reality"):

1. **Headless data/intelligence level (default, always on).** The
   [`fincept-bridge`](../services/fincept-bridge) service produces
   `market.snapshot.v1` events for the trading pipeline. It never needs a GUI
   and never blocks on one. This is the primary integration and is part of the
   core compose profile.

2. **Workspace level (optional, off by default).** For the "Fincept Workspace"
   tab in the UI, the real Fincept Terminal — a Qt6 desktop app — runs inside a
   container with a virtual X11 display (Xvfb) exposed through noVNC, embedded
   in Harmony as a workspace tab.

This document covers level 2, which is **opt-in** via the `fincept-gui` compose
profile and is **not** on the trading pipeline's critical path.

## Why it's optional

Fincept's own documentation states its Docker support is **Linux + X11,
dev/CI only**. Running a Qt GUI in a container (Xvfb + noVNC) is heavy relative
to Harmony's lightweight budget (spec §3), so it is off by default and must be
explicitly enabled. The headless pipeline is completely unaffected by whether
this profile runs.

## Enabling it

```bash
docker compose --profile fincept-gui up -d fincept-gui
# then open the "Fincept Workspace" tab in the Harmony UI (noVNC embed),
# or hit the noVNC endpoint directly on the mapped port.
```

Disable/stop it again with:

```bash
docker compose --profile fincept-gui down
```

## Status

The profile ships as a **documented scaffold**. Wiring the real
`Fincept-Corporation/FinceptTerminal` image (pinned to a v4.x release tag per
spec §0) behind Xvfb + noVNC, and embedding the noVNC canvas as a workspace
tab, is tracked for the Mission Control UI build-out (Phase 9) alongside the
other workspaces. Until then:

- The core pipeline runs fully headless via `fincept-bridge`.
- The dashboard labels each data panel's real source honestly (the
  `data_source` field on `market.snapshot.v1`), so when live Fincept surfaces
  are unavailable the UI shows exactly which upstream supplied the data.

## License note

Running Fincept Terminal here is within its free **AGPL-3.0** scope for
personal, single-user use only. Do not repackage, white-label, or offer it (or
the combined Harmony system) commercially or as a hosted service without a
Fincept commercial license, and do not strip Fincept trademarks. See the
[README](../README.md#license-compliance-hard-requirement).
