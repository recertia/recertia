import type { Station } from "./stations";

// High resolution background; all text is painted here so it is pixel-aligned
// with the card graphics (CSS2D centering was the source of the mismatch).
export const WALL_W = 5120;
export const WALL_H = 2048;

export function wallHits(stations: readonly Station[]) {
  const hits = [];
  stations.forEach((s, i) => {
    hits.push({
      id: s.id,
      x: 80 + (i % 5) * 990,
      y: 450 + Math.floor(i / 5) * 320,
      w: 940,
      h: 280,
    });
  });
  return hits;
}

export function paintWall(ctx: CanvasRenderingContext2D, stations: readonly Station[], selected?: string) {
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";

  // Background
  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, WALL_W, WALL_H);
  ctx.strokeStyle = "#fbbf24";
  ctx.lineWidth = 28;
  ctx.strokeRect(14, 14, WALL_W - 28, WALL_H - 28);

  // Title area
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(70, 40, WALL_W - 140, 170);

  ctx.fillStyle = "#f8fafc";
  ctx.font = "bold 92px system-ui, -apple-system, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("Instrumentation", WALL_W / 2, 100);

  ctx.fillStyle = "#94a3b8";
  ctx.font = "500 36px system-ui, -apple-system, sans-serif";
  ctx.fillText("BACK WALL · SAMPLE · CARDS DO NOT MOVE", WALL_W / 2, 165);

  // Summary strip
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(70, 220, WALL_W - 140, 140);

  ctx.fillStyle = "#f8fafc";
  ctx.font = "600 48px system-ui, -apple-system, sans-serif";
  ctx.fillText("Escalate 2   Watch 4   Ok 9   ·   soak 2/4   ·   canaries held", WALL_W / 2, 290);

  // Cards + text (perfectly registered)
  stations.forEach((s, i) => {
    const x = 80 + (i % 5) * 990;
    const y = 450 + Math.floor(i / 5) * 320;
    const color = s.health === "escalate" ? "#ef4444" : s.health === "watch" ? "#f59e0b" : "#22c55e";

    ctx.fillStyle = "#1e293b";
    ctx.fillRect(x, y, 940, 280);
    ctx.strokeStyle = color;
    ctx.lineWidth = 10;
    ctx.strokeRect(x, y, 940, 280);

    if (selected === s.id) {
      ctx.strokeStyle = "#fbbf24";
      ctx.lineWidth = 18;
      ctx.strokeRect(x - 10, y - 10, 960, 300);
    }

    // Station id
    ctx.fillStyle = color;
    ctx.font = "bold 56px system-ui, -apple-system, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(s.id.toUpperCase(), x + 28, y + 28);

    // Metrics
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "500 32px system-ui, -apple-system, sans-serif";
    ctx.fillText(s.metrics.failureClass, x + 28, y + 110);
    ctx.fillText(s.metrics.soakGate, x + 28, y + 160);
  });
}
