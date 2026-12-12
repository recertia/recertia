export const TASK_PLANE_IDS = [
  "intake",
  "retrieve",
  "plan",
  "fan_out",
  "solve",
  "validate",
  "join",
  "classify_failure",
  "evolve",
  "distill",
  "review",
  "store",
  "reject_draft",
  "record_dead_end",
  "finalize",
] as const;

export type StationId = (typeof TASK_PLANE_IDS)[number];

export type Health = "ok" | "watch" | "escalate";

export interface StationMetrics {
  failureClass: string;
  countsAgainstTrust: boolean;
  escalateReason: string;
  budgetUtilization: string; // e.g. "3/5 attempts" or "42% wall"
  recentActivity: string;    // e.g. "4 runs · 12m ago"
  soakGate: string;
  canary: string;
  causalLift: string;
  activity: string;
  library: string;
}

export interface Station {
  id: StationId;
  health: Health;
  metrics: StationMetrics;
}

// Global summary instruments (view-only sample)
export const SUMMARY = {
  soak: "W49–W50 counted · tabletop_ok · need W51+W52",
  canary: "33/33 hold · 0 false-pass",
  library: "12 / 20 active",
  costSplit: "control 18% · solve 82%",
  failureBreakdown: "criteria 2 · plan 1 · tool 0",
  escalateQueue: 2,
  controlArm: "present (5%)",
};

export const STATIONS: Station[] = TASK_PLANE_IDS.map((id) => {
  const isEscalate = id === "classify_failure" || id === "record_dead_end" || id === "reject_draft";
  const isWatch = id === "validate" || id === "evolve" || id === "distill";
  return {
    id,
    health: isEscalate ? "escalate" : isWatch ? "watch" : "ok",
    metrics: {
      failureClass: id === "classify_failure" ? "criteria" : id === "reject_draft" ? "plan" : "none",
      countsAgainstTrust: id === "classify_failure" || id === "evolve",
      escalateReason: isEscalate ? (id === "classify_failure" ? "criteria unsatisfiable" : "dead-end recorded") : "",
      budgetUtilization: id === "solve" ? "4/5 attempts" : id === "validate" ? "68% wall" : "1/5",
      recentActivity: id === "solve" ? "6 runs · 4m ago" : "2 runs · 18m ago",
      soakGate: "2 / 4 counted weeks",
      canary: "33/33 hold",
      causalLift: "+0.12 (sample)",
      activity: "ok",
      library: "healthy",
    },
  };
});

export function aggregateHealth(stations: readonly Station[]): Health {
  if (stations.some((s) => s.health === "escalate")) return "escalate";
  if (stations.some((s) => s.health === "watch")) return "watch";
  return "ok";
}
