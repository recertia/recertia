import type { Station } from "./stations";

export const WALL_W = 4800;
export const WALL_H = 2000;

export function wallHits(stations: readonly Station[]) {
  // Simplified hit regions for 15 cards. Tune x/y/w/h to match paint.
  const hits = [];
  stations.forEach((s, i) => {
    hits.push({ id: s.id, x: 80 + (i % 5) * 920, y: 240 + Math.floor(i / 5) * 280, w: 840, h: 240 });
  });
  return hits;
}

export function paintWall(ctx: CanvasRenderingContext2D, stations: readonly Station[], selected?: string) {
  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, WALL_W, WALL_H);
  ctx.strokeStyle = "#fbbf24";
  ctx.lineWidth = 24;
  ctx.strokeRect(12, 12, WALL_W - 24, WALL_H - 24);

  ctx.fillStyle = "#f8fafc";
  ctx.font = "700 96px IBM Plex Sans, sans-serif";
  ctx.fillText("Instrumentation", 80, 120);
  ctx.font = "36px IBM Plex Sans, sans-serif";
  ctx.fillStyle = "#94a3b8";
  ctx.fillText("BACK WALL · SAMPLE · CARDS DO NOT MOVE", 80, 190);

  // Summary strip
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(80, 230, WALL_W - 160, 130);
  ctx.fillStyle = "#f8fafc";
  ctx.font = "42px IBM Plex Sans, sans-serif";
  ctx.fillText("Escalate 2   Watch 4   Ok 9   ·   soak 2/4   ·   canaries held", 120, 310);

  // Cards (larger, higher res)
  stations.forEach((s, i) => {
    const x = 80 + (i % 5) * 920;
    const y = 400 + Math.floor(i / 5) * 300;
    const color = s.health === "escalate" ? "#ef4444" : s.health === "watch" ? "#f59e0b" : "#22c55e";
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(x, y, 840, 260);
    ctx.strokeStyle = color;
    ctx.lineWidth = 8;
    ctx.strokeRect(x, y, 840, 260);
    ctx.fillStyle = color;
    ctx.font = "700 48px IBM Plex Sans, sans-serif";
    ctx.fillText(s.id, x + 32, y + 64);
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "32px IBM Plex Sans, sans-serif";
    ctx.fillText(s.metrics.failureClass, x + 32, y + 120);
    ctx.fillText(s.metrics.soakGate, x + 32, y + 168);
    ctx.fillText(s.metrics.canary, x + 32, y + 216);
    if (selected === s.id) {
      ctx.strokeStyle = "#fbbf24";
      ctx.lineWidth = 16;
      ctx.strokeRect(x - 8, y - 8, 856, 276);
    }
  });
}
