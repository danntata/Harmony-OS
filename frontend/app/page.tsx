"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ActiveProfile,
  AuthError,
  EventEnvelope,
  UpdateInfo,
  bootstrapOwner,
  getActiveProfile,
  getKillStatus,
  getRecentEvents,
  getUpdates,
  login,
  refresh,
} from "./lib/api";
import { Derived, STAGES, Stage, derive } from "./lib/derive";

type View = "mission" | "system";

export default function App() {
  const [token, setToken] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);

  // Try a silent refresh (httpOnly cookie) on first load.
  useEffect(() => {
    refresh()
      .then((t) => setToken(t))
      .finally(() => setBooting(false));
  }, []);

  if (booting) return <Splash />;
  if (!token) return <AuthScreen onAuthed={setToken} />;
  return <Shell token={token} onExpire={() => setToken(null)} />;
}

function Splash() {
  return (
    <main className="center-screen">
      <div className="pulse" style={{ color: "var(--text-muted)" }}>
        Harmony OS
      </div>
    </main>
  );
}

function AuthScreen({ onAuthed }: { onAuthed: (t: string) => void }) {
  const [mode, setMode] = useState<"login" | "bootstrap">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const token = mode === "login" ? await login(email, password) : await bootstrapOwner(email, password);
      onAuthed(token);
    } catch (err) {
      setError(err instanceof AuthError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="center-screen">
      <form className="glass auth-card" onSubmit={submit}>
        <div className="auth-brand">
          <h1>Harmony OS</h1>
          <span style={{ color: "var(--text-muted)" }}>
            {mode === "login" ? "Sign in to your workspace" : "Create the owner account"}
          </span>
        </div>
        <input
          className="field"
          type="email"
          placeholder="you@example.com"
          value={email}
          autoComplete="username"
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <input
          className="field"
          type="password"
          placeholder={mode === "login" ? "Password" : "Password (min 12 chars)"}
          value={password}
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {error && <div className="auth-error">{error}</div>}
        <button className="btn-primary" disabled={busy} type="submit">
          {busy ? "…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            setMode(mode === "login" ? "bootstrap" : "login");
            setError(null);
          }}
        >
          {mode === "login" ? "First run? Create the owner account" : "Have an account? Sign in"}
        </button>
      </form>
    </main>
  );
}

function Shell({ token, onExpire }: { token: string; onExpire: () => void }) {
  const [view, setView] = useState<View>("mission");
  const [events, setEvents] = useState<EventEnvelope[]>([]);
  const [profile, setProfile] = useState<ActiveProfile | null>(null);
  const [killed, setKilled] = useState(false);
  const tokenRef = useRef(token);
  tokenRef.current = token;

  const poll = useCallback(async () => {
    try {
      const [ev, prof, kill] = await Promise.all([
        getRecentEvents(tokenRef.current),
        getActiveProfile(tokenRef.current).catch(() => null),
        getKillStatus(tokenRef.current).catch(() => ({ engaged: false })),
      ]);
      setEvents(ev);
      setProfile(prof);
      setKilled(kill.engaged);
    } catch (err) {
      if (err instanceof AuthError) {
        const t = await refresh();
        if (t) {
          tokenRef.current = t;
        } else {
          onExpire();
        }
      }
    }
  }, [onExpire]);

  useEffect(() => {
    poll();
    const id = setInterval(poll, 3000);
    return () => clearInterval(id);
  }, [poll]);

  const d = derive(events);

  return (
    <main className="shell">
      <Header view={view} setView={setView} profile={profile} killed={killed} />
      {view === "mission" ? (
        <MissionControl d={d} />
      ) : (
        <SystemPage token={tokenRef.current} profile={profile} />
      )}
    </main>
  );
}

function Header({
  view,
  setView,
  profile,
  killed,
}: {
  view: View;
  setView: (v: View) => void;
  profile: ActiveProfile | null;
  killed: boolean;
}) {
  return (
    <header className="topbar">
      <div className="brand-row">
        <h1>Harmony OS</h1>
        <nav className="nav">
          <button className={view === "mission" ? "nav-item active" : "nav-item"} onClick={() => setView("mission")}>
            Mission Control
          </button>
          <button className={view === "system" ? "nav-item active" : "nav-item"} onClick={() => setView("system")}>
            System
          </button>
        </nav>
      </div>
      <div className="status-row">
        {profile && (
          <span className="chip chip-info" title="Active AI provider">
            {profile.provider} · {profile.model}
          </span>
        )}
        {killed && <span className="chip chip-danger">HALTED</span>}
        <span className="chip chip-demo">DEMO</span>
      </div>
    </header>
  );
}

function Pipeline({ active }: { active: Set<Stage> }) {
  const labels: Record<Stage, string> = {
    fincept: "Fincept",
    tradingagents: "TradingAgents",
    vibetrading: "Vibe Trading",
    risk: "Risk",
    broker: "Broker",
  };
  return (
    <section className="glass pipeline">
      <span className="pipeline-lead">Market Data</span>
      <span className="pipeline-arrow">→</span>
      {STAGES.map((s, i) => (
        <span key={s} className="pipeline-node">
          <span className={active.has(s) ? "dot dot-live" : "dot"} />
          <span className={active.has(s) ? "stage stage-live" : "stage"}>{labels[s]}</span>
          {i < STAGES.length - 1 && <span className="pipeline-arrow">→</span>}
        </span>
      ))}
    </section>
  );
}

function MissionControl({ d }: { d: Derived }) {
  return (
    <>
      <Pipeline active={d.activeStages} />
      <section className="panels">
        <Panel question="What is happening in the market?" title="Fincept Intelligence">
          {d.snapshots.length === 0 ? (
            <Empty text="Waiting for market snapshots…" />
          ) : (
            <ul className="rows">
              {d.snapshots.map((s) => (
                <li key={s.symbol} className="row">
                  <span className="row-main">{s.symbol}</span>
                  <span className="num row-val">{fmt(s.price)}</span>
                  <RegimeBadge regime={s.regime} />
                  <span className="row-sub">{s.dataSource}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel question="What do the AI analysts think?" title="AI Analysts">
          {!d.recommendation ? (
            <Empty text="No current recommendation" />
          ) : (
            <div className="stack">
              <div className="headline">
                <DirBadge dir={d.recommendation.direction} />
                <span className="headline-sym">{d.recommendation.symbol}</span>
                <span className="conf num">{(d.recommendation.confidence * 100).toFixed(0)}%</span>
              </div>
              <ul className="reasons">
                {d.recommendation.reasoning.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          )}
        </Panel>

        <Panel question="What should be done?" title="Strategy & Automation">
          {!d.plan ? (
            <Empty text="No active plan" />
          ) : (
            <div className="stack">
              <div className="headline">
                <DirBadge dir={d.plan.direction} />
                <span className="headline-sym">{d.plan.symbol}</span>
                <span className="chip chip-demo">{d.plan.mode}</span>
              </div>
              <dl className="kv">
                <div><dt>Size</dt><dd className="num">{fmt(d.plan.positionSize)}</dd></div>
                <div><dt>Risk</dt><dd className="num">{d.plan.riskPct}%</dd></div>
                <div><dt>Strategy</dt><dd>{d.plan.strategy}</dd></div>
              </dl>
            </div>
          )}
        </Panel>

        <Panel question="What actually happened?" title="Broker">
          <div className="broker-stats">
            <Stat label="Approved" value={d.approvals} tone="success" />
            <Stat label="Rejected" value={d.rejections} tone="danger" />
            <Stat label="Filled" value={d.counts["trade.executed.v1"] ?? 0} tone="info" />
          </div>
          {d.executions.length === 0 ? (
            <Empty text="No executions yet" />
          ) : (
            <ul className="rows">
              {d.executions.map((x) => (
                <li key={x.orderId} className="row">
                  <span className="row-main">{x.orderId}</span>
                  <span className={`chip chip-${x.status === "filled" ? "success" : "danger"}`}>{x.status}</span>
                  <span className="num row-val">{x.fillPrice ? fmt(x.fillPrice) : "—"}</span>
                  <span className="row-sub">{x.broker} · {x.mode}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </section>
    </>
  );
}

function SystemPage({ token, profile }: { token: string; profile: ActiveProfile | null }) {
  const [updates, setUpdates] = useState<UpdateInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getUpdates(token)
      .then(setUpdates)
      .catch(() => setError("Could not reach upstreams"));
  }, [token]);

  return (
    <section className="panels-single">
      <Panel question="Configurable · local or cloud" title="AI Provider">
        {profile ? (
          <dl className="kv">
            <div><dt>Profile</dt><dd>{profile.name}</dd></div>
            <div><dt>Provider</dt><dd>{profile.provider}</dd></div>
            <div><dt>Model</dt><dd>{profile.model}</dd></div>
            <div><dt>Deep</dt><dd>{profile.deep_model ?? profile.model}</dd></div>
            <div><dt>Quick</dt><dd>{profile.quick_model ?? profile.model}</dd></div>
          </dl>
        ) : (
          <Empty text="No active provider profile — configure one to enable live AI." />
        )}
      </Panel>

      <Panel question="Pinned upstreams · health-gated" title="Updates">
        {error && <Empty text={error} />}
        {!updates && !error && <Empty text="Checking upstreams…" />}
        {updates && (
          <ul className="rows">
            {updates.map((u) => {
              const behind = u.latest_version && u.current_version !== u.latest_version;
              return (
                <li key={u.repo} className="row">
                  <span className="row-main">{u.repo}</span>
                  <span className="row-sub">{u.github_repo}</span>
                  <span className="num row-val">{u.current_version ?? "—"}</span>
                  <span className="pipeline-arrow">→</span>
                  <span className={behind ? "chip chip-info" : "chip chip-success"}>
                    {u.latest_version ?? "?"}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>
    </section>
  );
}

// --- small presentational helpers ---

function Panel({ question, title, children }: { question: string; title: string; children: React.ReactNode }) {
  return (
    <article className="glass panel">
      <span className="panel-q">{question}</span>
      <h2 className="panel-title">{title}</h2>
      <div className="panel-body">{children}</div>
    </article>
  );
}

function Empty({ text }: { text: string }) {
  return <div className="empty">{text}</div>;
}

function Stat({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <div className="stat">
      <span className={`stat-value num tone-${tone}`}>{value}</span>
      <span className="stat-label">{label}</span>
    </div>
  );
}

function RegimeBadge({ regime }: { regime: string | null }) {
  const tone = regime === "risk-on" ? "success" : regime === "risk-off" ? "danger" : "muted";
  return <span className={`chip chip-${tone}`}>{regime ?? "—"}</span>;
}

function DirBadge({ dir }: { dir: string }) {
  return <span className={`chip chip-${dir === "LONG" ? "success" : "danger"}`}>{dir}</span>;
}

function fmt(v: string): string {
  const n = Number(v);
  if (!isFinite(n)) return v;
  return n.toLocaleString(undefined, { maximumFractionDigits: 2 });
}
