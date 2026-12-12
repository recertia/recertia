# Recertia Instrumentation Panel (view-only client)

2D full-viewport instrumentation board for the 15-node task plane.

- Client of the headless core (ADR-0012). No writes, no 16th node.
- Pure React + CSS. No Three.js, no factory floor.
- Entire viewport is the board. Cards show all sample metrics.
- Sample metrics are non-live.

## Run locally

```bash
cd src/recertia/console/factory-floor
npm install
npm run dev
```

Requires Node. Open the URL Vite prints (default http://localhost:5173).
