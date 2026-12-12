// View-only 2D instrumentation panel (ADR-0012 client).
// Full viewport is the board. No factory floor, no Three.js.

import { STATIONS, SUMMARY, aggregateHealth, type Station } from "./stations";

const HEALTH_COLOR: Record<Station["health"], string> = {
  escalate: "#ef4444",
  watch: "#f59e0b",
  ok: "#22c55e",
};

function SummaryBar({ stations }: { stations: readonly Station[] }) {
  const escalate = stations.filter((s) => s.health === "escalate").length;
  const watch = stations.filter((s) => s.health === "watch").length;
  const ok = stations.filter((s) => s.health === "ok").length;
  const overall = aggregateHealth(stations);

  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        gap: "10px 18px",
        alignItems: "center",
        padding: "10px 18px",
        background: "#1e293b",
        borderBottom: "1px solid #334155",
        fontSize: 14,
        fontWeight: 600,
      }}
    >
      <span style={{ color: HEALTH_COLOR.escalate }}>Escalate {escalate}</span>
      <span style={{ color: HEALTH_COLOR.watch }}>Watch {watch}</span>
      <span style={{ color: HEALTH_COLOR.ok }}>Ok {ok}</span>
      <span style={{ color: "#64748b" }}>|</span>
      <span title="Soak progress">{SUMMARY.soak}</span>
      <span style={{ color: "#64748b" }}>|</span>
      <span>{SUMMARY.canary}</span>
      <span style={{ color: "#64748b" }}>|</span>
      <span>{SUMMARY.library}</span>
      <span style={{ color: "#64748b" }}>|</span>
      <span>{SUMMARY.costSplit}</span>
      <span style={{ color: "#64748b" }}>|</span>
      <span>{SUMMARY.failureBreakdown}</span>
      <span style={{ color: "#64748b" }}>|</span>
      <span>queue {SUMMARY.escalateQueue}</span>
      <span style={{ color: "#64748b" }}>|</span>
      <span>{SUMMARY.controlArm}</span>
      <span style={{ marginLeft: "auto", color: HEALTH_COLOR[overall], fontSize: 13 }}>
        overall {overall}
      </span>
    </div>
  );
}

function StationCard({ station }: { station: Station }) {
  const color = HEALTH_COLOR[station.health];
  const m = station.metrics;

  return (
    <div
      style={{
        background: "#1e293b",
        border: `3px solid ${color}`,
        borderRadius: 8,
        padding: "10px 12px",
        display: "flex",
        flexDirection: "column",
        gap: 3,
        minHeight: 0,
        overflow: "hidden",
        fontSize: 12.5,
      }}
    >
      <div
        style={{
          fontSize: 16,
          fontWeight: 700,
          color,
          textTransform: "uppercase",
          letterSpacing: "0.03em",
          marginBottom: 2,
        }}
      >
        {station.id}
      </div>
      <div style={{ color: "#cbd5e1", display: "grid", gap: 1, lineHeight: 1.3 }}>
        <div>
          <span style={{ color: "#94a3b8" }}>fail</span> {m.failureClass}
          {m.countsAgainstTrust ? " · trust" : ""}
        </div>
        {m.escalateReason ? (
          <div style={{ color: color }}>
            <span style={{ color: "#94a3b8" }}>why</span> {m.escalateReason}
          </div>
        ) : null}
        <div>
          <span style={{ color: "#94a3b8" }}>budget</span> {m.budgetUtilization}
        </div>
        <div>
          <span style={{ color: "#94a3b8" }}>recent</span> {m.recentActivity}
        </div>
        <div>
          <span style={{ color: "#94a3b8" }}>soak</span> {m.soakGate}
        </div>
        <div>
          <span style={{ color: "#94a3b8" }}>canary</span> {m.canary}
        </div>
        <div>
          <span style={{ color: "#94a3b8" }}>lift</span> {m.causalLift}
        </div>
        <div>
          <span style={{ color: "#94a3b8" }}>lib</span> {m.library}
        </div>
      </div>
    </div>
  );
}

export function FactoryCanvas() {
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        background: "#0b1220",
        color: "#f8fafc",
        fontFamily: "system-ui, -apple-system, sans-serif",
        overflow: "hidden",
      }}
    >
      <header
        style={{
          padding: "10px 18px 4px",
          borderBottom: "1px solid #fbbf24",
        }}
      >
        <h1 style={{ margin: 0, fontSize: 26, fontWeight: 700 }}>Instrumentation</h1>
        <div style={{ color: "#94a3b8", fontSize: 12, marginTop: 2 }}>
          2D panel · sample data · full instrument set
        </div>
      </header>
      <SummaryBar stations={STATIONS} />
      <div
        style={{
          flex: 1,
          display: "grid",
          gridTemplateColumns: "repeat(5, 1fr)",
          gridTemplateRows: "repeat(3, 1fr)",
          gap: 8,
          padding: 10,
          minHeight: 0,
        }}
      >
        {STATIONS.map((s) => (
          <StationCard key={s.id} station={s} />
        ))}
      </div>
    </div>
  );
}
