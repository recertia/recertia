// View-only 2D instrumentation panel (ADR-0012 client).
// Full viewport is the board. No factory floor, no Three.js.

import { STATIONS, aggregateHealth, type Station } from "./stations";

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
        gap: 24,
        alignItems: "center",
        padding: "12px 24px",
        background: "#1e293b",
        borderBottom: "1px solid #334155",
        fontSize: 18,
        fontWeight: 600,
      }}
    >
      <span style={{ color: HEALTH_COLOR.escalate }}>Escalate {escalate}</span>
      <span style={{ color: HEALTH_COLOR.watch }}>Watch {watch}</span>
      <span style={{ color: HEALTH_COLOR.ok }}>Ok {ok}</span>
      <span style={{ color: "#94a3b8" }}>·</span>
      <span>soak 2/4</span>
      <span style={{ color: "#94a3b8" }}>·</span>
      <span>canaries held</span>
      <span style={{ marginLeft: "auto", color: HEALTH_COLOR[overall], fontSize: 14 }}>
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
        padding: "14px 16px",
        display: "flex",
        flexDirection: "column",
        gap: 6,
        minHeight: 0,
        overflow: "hidden",
      }}
    >
      <div
        style={{
          fontSize: 20,
          fontWeight: 700,
          color,
          textTransform: "uppercase",
          letterSpacing: "0.03em",
        }}
      >
        {station.id}
      </div>
      <div style={{ fontSize: 13, color: "#cbd5e1", display: "grid", gap: 2 }}>
        <div>
          <span style={{ color: "#94a3b8" }}>failure</span> {m.failureClass}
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
          <span style={{ color: "#94a3b8" }}>activity</span> {m.activity}
        </div>
        <div>
          <span style={{ color: "#94a3b8" }}>library</span> {m.library}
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
          padding: "16px 24px 8px",
          borderBottom: "1px solid #fbbf24",
        }}
      >
        <h1 style={{ margin: 0, fontSize: 32, fontWeight: 700 }}>Instrumentation</h1>
        <div style={{ color: "#94a3b8", fontSize: 14, marginTop: 4 }}>
          BACK WALL · SAMPLE · CARDS DO NOT MOVE · 2D panel
        </div>
      </header>
      <SummaryBar stations={STATIONS} />
      <div
        style={{
          flex: 1,
          display: "grid",
          gridTemplateColumns: "repeat(5, 1fr)",
          gridTemplateRows: "repeat(3, 1fr)",
          gap: 12,
          padding: 16,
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
