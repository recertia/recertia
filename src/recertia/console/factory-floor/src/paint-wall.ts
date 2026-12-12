import type { Station } from "./stations";

export const WALL_W = 3600;
export const WALL_H = 1400;

export function wallHits(stations: readonly Station[]) {
  // Simplified hit regions for 15 cards. Tune x/y/w/h to match paint.
  const hits = [];
  // Escalate column, Watch, Ok — layout to be refined
  stations.forEach((s, i) => {
    hits.push({ id: s.id, x: 60 + (i % 5) * 690, y: 180 + Math.floor(i / 5) * 210, w: 630, h: 180 });
  });
  return hits;
}

export function paintWall(ctx: CanvasRenderingContext2D, stations: readonly Station[], selected?: string) {
  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, WALL_W, WALL_H);
  ctx.strokeStyle = "#fbbf24";
  ctx.lineWidth = 18;
  ctx.strokeRect(9, 9, WALL_W - 18, WALL_H - 18);

  ctx.fillStyle = "#f8fafc";
  ctx.font = "700 72px IBM Plex Sans, sans-serif";
  ctx.fillText("Instrumentation", 60, 90);
  ctx.font = "28px IBM Plex Sans, sans-serif";
  ctx.fillStyle = "#94a3b8";
  ctx.fillText("BACK WALL · SAMPLE · CARDS DO NOT MOVE", 60, 140);

  // Summary strip
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(60, 170, WALL_W - 120, 100);
  ctx.fillStyle = "#f8fafc";
  ctx.font = "32px IBM Plex Sans, sans-serif";
  ctx.fillText("Escalate 2   Watch 4   Ok 9   ·   soak 2/4   ·   canaries held", 90, 230);

  // Cards (larger)
  stations.forEach((s, i) => {
    const x = 60 + (i % 5) * 690;
    const y = 300 + Math.floor(i / 5) * 220;
    const color = s.health === "escalate" ? "#ef4444" : s.health === "watch" ? "#f59e0b" : "#22c55e";
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(x, y, 630, 200);
    ctx.strokeStyle = color;
    ctx.lineWidth = 6;
    ctx.strokeRect(x, y, 630, 200);
    ctx.fillStyle = color;
    ctx.font = "700 36px IBM Plex Sans, sans-serif";
    ctx.fillText(s.id, x + 24, y + 48);
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "24px IBM Plex Sans, sans-serif";
    ctx.fillText(s.metrics.failureClass, x + 24, y + 90);
    ctx.fillText(s.metrics.soakGate, x + 24, y + 126);
    ctx.fillText(s.metrics.canary, x + 24, y + 162);
    if (selected === s.id) {
      ctx.strokeStyle = "#fbbf24";
      ctx.lineWidth = 12;
      ctx.strokeRect(x - 6, y - 6, 642, 212);
    }
  });
}
