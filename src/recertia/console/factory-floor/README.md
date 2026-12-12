# Recertia Factory Floor (view-only client)

Three.js + React visualization of the 15-node execution graph.

- Client of the headless core (ADR-0012). No writes, no 16th node.
- Starting camera is fully zoomed out.
- Instrumentation board text is painted on the high-res CanvasTexture (pixel-aligned with card graphics). Floor is framed lower in the viewport.
- Sample metrics are non-live.

## Run locally

```bash
cd src/recertia/console/factory-floor
npm install
npm run dev
```

Requires Node. Open the URL Vite prints (default http://localhost:5173).

This directory is self-contained: the source (`FactoryCanvas.tsx`, `stations.ts`, `paint-wall.ts`) lives under `src/` alongside the Vite/React entry point.
