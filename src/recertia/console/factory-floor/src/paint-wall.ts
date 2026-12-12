import type { Station } from "./stations";

export const WALL_W = 2400;
export const WALL_H = 900;

export function wallHits(stations: readonly Station[]) {
  // Simplified hit regions for 15 cards. Tune x/y/w/h to match paint.
  const hits = [];
  // Escalate column, Watch, Ok — layout to be refined
  stations.forEach((s, i) => {
    hits.push({ id: s.id, x: 40 + (i % 5) * 460, y: 120 + Math.floor(i / 5) * 140, w: 420, h: 120 });
  });
  return hits;
}

export function paintWall(ctx: CanvasRenderingContext2D, stations: readonly Station[], selected?: string) {
  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, WALL_W, WALL_H);
  ctx.strokeStyle = "#fbbf24";
  ctx.lineWidth = 12;
  ctx.strokeRect(6, 6, WALL_W - 12, WALL_H - 12);

  ctx.fillStyle = "#f8fafc";
  ctx.font = "700 36px IBM Plex Sans, sans-serif";
  ctx.fillText("Instrumentation", 40, 60);
  ctx.font = "16px IBM Plex Sans, sans-serif";
  ctx.fillStyle = "#94a3b8";
  ctx.fillText("BACK WALL · SAMPLE · CARDS DO NOT MOVE", 40, 92);

  // Summary strip
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(40, 110, WALL_W - 80, 70);
  ctx.fillStyle = "#f8fafc";
  ctx.font = "18px IBM Plex Sans, sans-serif";
  ctx.fillText("Escalate 2   Watch 4   Ok 9   ·   soak 2/4   ·   canaries held", 60, 150);

  // Cards (compact)
  stations.forEach((s, i) => {
    const x = 40 + (i % 5) * 460;
    const y = 200 + Math.floor(i / 5) * 160;
    const color = s.health === "escalate" ? "#ef4444" : s.health === "watch" ? "#f59e0b" : "#22c55e";
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(x, y, 420, 140);
    ctx.strokeStyle = color;
    ctx.lineWidth = 4;
    ctx.strokeRect(x, y, 420, 140);
    ctx.fillStyle = color;
    ctx.font = "700 20px IBM Plex Sans, sans-serif";
    ctx.fillText(s.id, x + 16, y + 32);
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "14px IBM Plex Sans, sans-serif";
    ctx.fillText(s.metrics.failureClass, x + 16, y + 60);
    ctx.fillText(s.metrics.soakGate, x + 16, y + 84);
    ctx.fillText(s.metrics.canary, x + 16, y + 108);
    if (selected === s.id) {
      ctx.strokeStyle = "#fbbf24";
      ctx.lineWidth = 8;
      ctx.strokeRect(x - 4, y - 4, 428, 148);
    }
  });
}
