import type { EventEnvelope } from "./api";

// Events arrive newest-first from the API.

export interface Snapshot {
  symbol: string;
  price: string;
  regime: string | null;
  dataSource: string | null;
  indicators: Record<string, number>;
}

export interface Recommendation {
  symbol: string;
  direction: string;
  confidence: number;
  reasoning: string[];
}

export interface Plan {
  symbol: string;
  direction: string;
  positionSize: string;
  riskPct: number;
  strategy: string;
  mode: string;
}

export interface Execution {
  symbol?: string;
  broker: string;
  orderId: string;
  status: string;
  fillPrice: string | null;
  mode: string;
}

export type Stage = "fincept" | "tradingagents" | "vibetrading" | "risk" | "broker";
export const STAGES: Stage[] = ["fincept", "tradingagents", "vibetrading", "risk", "broker"];

const STAGE_EVENT: Record<string, Stage> = {
  "market.snapshot.v1": "fincept",
  "trade.recommendation.v1": "tradingagents",
  "trade.plan.v1": "vibetrading",
  "trade.approved.v1": "risk",
  "trade.rejected.v1": "risk",
  "trade.executed.v1": "broker",
};

export interface Derived {
  snapshots: Snapshot[];
  recommendation: Recommendation | null;
  plan: Plan | null;
  executions: Execution[];
  activeStages: Set<Stage>;
  counts: Record<string, number>;
  approvals: number;
  rejections: number;
}

function num(v: unknown): number {
  return typeof v === "number" ? v : Number(v ?? 0);
}
function str(v: unknown): string {
  return v == null ? "" : String(v);
}

export function derive(events: EventEnvelope[], recentWindowMs = 15000): Derived {
  const now = Date.now();
  const snapshots = new Map<string, Snapshot>();
  let recommendation: Recommendation | null = null;
  let plan: Plan | null = null;
  const executions: Execution[] = [];
  const activeStages = new Set<Stage>();
  const counts: Record<string, number> = {};
  let approvals = 0;
  let rejections = 0;

  for (const e of events) {
    counts[e.event] = (counts[e.event] ?? 0) + 1;
    const p = e.payload;

    const fresh = now - new Date(e.timestamp).getTime() < recentWindowMs;
    const stage = STAGE_EVENT[e.event];
    if (stage && fresh) activeStages.add(stage);
    if (e.event === "pipeline.status.v1" && fresh) {
      const s = str(p.stage) as Stage;
      if (STAGES.includes(s)) activeStages.add(s);
    }

    if (e.event === "market.snapshot.v1") {
      const symbol = str(p.symbol);
      if (!snapshots.has(symbol)) {
        snapshots.set(symbol, {
          symbol,
          price: str(p.price),
          regime: (p.regime as string) ?? null,
          dataSource: (p.data_source as string) ?? null,
          indicators: (p.indicators as Record<string, number>) ?? {},
        });
      }
    } else if (e.event === "trade.recommendation.v1" && !recommendation) {
      recommendation = {
        symbol: str(p.symbol),
        direction: str(p.direction),
        confidence: num(p.confidence),
        reasoning: (p.reasoning as string[]) ?? [],
      };
    } else if (e.event === "trade.plan.v1" && !plan) {
      plan = {
        symbol: str(p.symbol),
        direction: str(p.direction),
        positionSize: str(p.position_size),
        riskPct: num(p.risk_pct),
        strategy: str(p.strategy),
        mode: str(p.mode),
      };
    } else if (e.event === "trade.approved.v1") {
      approvals += 1;
    } else if (e.event === "trade.rejected.v1") {
      rejections += 1;
    } else if (e.event === "trade.executed.v1" && executions.length < 6) {
      executions.push({
        broker: str(p.broker),
        orderId: str(p.order_id),
        status: str(p.status),
        fillPrice: (p.fill_price as string) ?? null,
        mode: str(p.mode),
      });
    }
  }

  return {
    snapshots: [...snapshots.values()].slice(0, 5),
    recommendation,
    plan,
    executions,
    activeStages,
    counts,
    approvals,
    rejections,
  };
}
