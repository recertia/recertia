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

export interface Station {
  id: StationId;
  health: Health;
  metrics: {
    failureClass: string;
    soakGate: string;
    canary: string;
    causalLift: string;
    activity: string;
    library: string;
  };
}

export const STATIONS: Station[] = TASK_PLANE_IDS.map((id) => ({
  id,
  health: id === "classify_failure" || id === "record_dead_end" ? "escalate" : id === "validate" || id === "evolve" ? "watch" : "ok",
  metrics: {
    failureClass: id === "classify_failure" ? "criteria-miss (sample)" : "none",
    soakGate: "2 / 4 counted weeks",
    canary: "33/33 hold",
    causalLift: "+0.12 (sample)",
    activity: "ok",
    library: "healthy",
  },
}));

export function aggregateHealth(stations: readonly Station[]): Health {
  if (stations.some((s) => s.health === "escalate")) return "escalate";
  if (stations.some((s) => s.health === "watch")) return "watch";
  return "ok";
}
