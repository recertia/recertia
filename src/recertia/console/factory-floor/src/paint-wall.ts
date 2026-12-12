import type { Station } from "./stations";

export const WALL_W = 5120;
export const WALL_H = 2048;

export function wallHits(stations: readonly Station[]) {
  const hits = [];
  stations.forEach((s, i) => {
    hits.push({ id: s.id, x: 90 + (i % 5) * 980, y: 260 + Math.floor(i / 5) * 300, w: 900, h: 260 });
  });
  return hits;
}

export function paintWall(ctx: CanvasRenderingContext2D, stations: readonly Station[], selected?: string) {
  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, WALL_W, WALL_H);
  ctx.strokeStyle = "#fbbf24";
  ctx.lineWidth = 28;
  ctx.strokeRect(14, 14, WALL_W - 28, WALL_H - 28);

  // Background graphics only — text is overlaid via CSS2D for crispness
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(90, 250, WALL_W - 180, 140);

  // Cards (graphics only)
  stations.forEach((s, i) => {
    const x = 90 + (i % 5) * 980;
    const y = 430 + Math.floor(i / 5) * 320;
    const color = s.health === "escalate" ? "#ef4444" : s.health === "watch" ? "#f59e0b" : "#22c55e";
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(x, y, 900, 280);
    ctx.strokeStyle = color;
    ctx.lineWidth = 10;
    ctx.strokeRect(x, y, 900, 280);
    if (selected === s.id) {
      ctx.strokeStyle = "#fbbf24";
      ctx.lineWidth = 18;
      ctx.strokeRect(x - 8, y - 8, 916, 296);
    }
  });
}
