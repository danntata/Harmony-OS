# Harmony OS — Event Schema Registry

All inter-service communication happens through versioned JSON events on Redis
Streams (stream `harmony.events`). Services never call each other directly.
Schemas are defined and validated with Pydantic in
[`packages/harmony_core/harmony_core/events.py`](../../packages/harmony_core/harmony_core/events.py);
this document is the human-readable registry. Breaking changes require a new
version suffix (`.v2`) — existing versions are immutable.

## Envelope (all events)

| Field | Type | Notes |
|---|---|---|
| `event` | string | `<domain>.<name>.v<N>`, e.g. `trade.recommendation.v1` |
| `source` | string | producing service, e.g. `tradingagents`, `fincept-bridge`, `harmony-risk` |
| `timestamp` | ISO-8601 UTC | when produced |
| `event_id` | UUID | unique per event |
| `correlation_id` | UUID \| null | links every event in one pipeline run |
| `payload` | object | schema per event name, below |

## Pipeline events (v1)

### `market.snapshot.v1` — source: `fincept-bridge`
`symbol`, `price` (decimal), `indicators` (map name→value), `news` (list of
`{headline, sentiment}`), `regime` (string, e.g. `risk-on`), `as_of` (ISO-8601),
`data_source` (optional string — the upstream that actually supplied the data,
e.g. `yahoo`/`synthetic`; surfaced in the UI for honest source labeling).

### `trade.recommendation.v1` — source: `tradingagents`
`symbol`, `direction` (`LONG`|`SHORT`), `confidence` (0–1), `entry`,
`stop_loss`, `take_profit` (decimals), `reasoning` (list of strings).

### `trade.plan.v1` — source: `vibetrading`
`symbol`, `direction`, `entry`, `stop_loss`, `take_profit`, `position_size`
(decimal, units), `risk_pct` (0–100), `strategy` (string id), `mode`
(`demo`|`live`), `recommendation_event_id` (UUID).

### `trade.approved.v1` / `trade.rejected.v1` — source: `harmony-risk`
`plan_event_id` (UUID), `checks` (map check-name→`pass`|`fail`), and for
rejections a `reason` (string). Approvals additionally carry an optional
executable order snapshot (`symbol`, `direction`, `position_size`, `entry`,
`mode`) so the Broker Gateway can act on the approval directly.

### `trade.executed.v1` — source: `broker-gateway`
`plan_event_id` (UUID), `broker` (string), `order_id` (string), `status`
(`filled`|`partial`|`rejected`), `fill_price` (decimal|null), `mode`
(`demo`|`live`).

### `pipeline.status.v1` — source: `orchestrator`
`stage` (`fincept`|`tradingagents`|`vibetrading`|`risk`|`broker`), `status`
(`received`), `ref_event_id` (UUID of the observed event). Drives the live
pipeline view. The orchestrator never republishes status for status events.
