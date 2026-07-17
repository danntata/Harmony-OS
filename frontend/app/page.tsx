const PIPELINE_STAGES = [
  "Market Data",
  "Fincept",
  "TradingAgents",
  "Vibe Trading",
  "Risk",
  "Broker",
] as const;

const PANELS = [
  {
    title: "Fincept Intelligence",
    question: "What is happening in the market?",
    note: "Regime, trending assets, news, calendar — wired in Phase 3 (fincept-bridge).",
  },
  {
    title: "AI Analysts",
    question: "What do the AI analysts think?",
    note: "Per-agent stance, consensus, confidence — wired in Phase 4 (TradingAgents).",
  },
  {
    title: "Strategy & Automation",
    question: "What should be done?",
    note: "Strategy, entry / stop / target, sizing — wired in Phase 5 (Vibe-Trading).",
  },
  {
    title: "Broker",
    question: "What actually happened?",
    note: "Mode, balance, open trades, latency, P/L — wired in Phase 6 (Broker Gateway).",
  },
] as const;

export default function MissionControl() {
  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-8 px-10 py-8">
      <header className="flex items-center justify-between">
        <div className="flex items-baseline gap-4">
          <h1 className="text-2xl font-semibold tracking-tight">Harmony OS</h1>
          <span className="text-sm" style={{ color: "var(--text-muted)" }}>
            Mission Control
          </span>
        </div>
        <div className="flex items-center gap-3">
          <span
            className="rounded-full px-4 py-1.5 text-xs font-semibold tracking-widest"
            style={{
              color: "var(--warning)",
              background: "rgba(232, 163, 61, 0.12)",
              border: "1px solid rgba(232, 163, 61, 0.35)",
            }}
          >
            DEMO
          </span>
        </div>
      </header>

      <section className="glass flex items-center justify-between px-8 py-5">
        {PIPELINE_STAGES.map((stage, i) => (
          <div key={stage} className="flex items-center gap-4">
            <div className="flex items-center gap-2.5">
              <span
                className="h-2 w-2 rounded-full"
                style={{ background: "var(--text-muted)", opacity: 0.5 }}
              />
              <span className="text-sm" style={{ color: "var(--text-muted)" }}>
                {stage}
              </span>
            </div>
            {i < PIPELINE_STAGES.length - 1 && (
              <span style={{ color: "var(--border-soft)" }}>—</span>
            )}
          </div>
        ))}
      </section>

      <section className="grid flex-1 grid-cols-1 gap-6 md:grid-cols-2">
        {PANELS.map((panel) => (
          <article key={panel.title} className="glass flex flex-col gap-3 p-8">
            <span
              className="text-xs uppercase tracking-widest"
              style={{ color: "var(--accent-ice)" }}
            >
              {panel.question}
            </span>
            <h2 className="text-lg font-medium">{panel.title}</h2>
            <p className="text-sm leading-6" style={{ color: "var(--text-muted)" }}>
              {panel.note}
            </p>
          </article>
        ))}
      </section>

      <footer
        className="pb-2 text-center text-xs"
        style={{ color: "var(--text-muted)" }}
      >
        Personal use only · Fincept Terminal (AGPL-3.0) · TradingAgents (Apache-2.0) ·
        Vibe-Trading (MIT)
      </footer>
    </main>
  );
}
