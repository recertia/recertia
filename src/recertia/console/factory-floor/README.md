# Recertia Factory Floor (view-only client)

Three.js + React visualization of the 15-node execution graph.

- Client of the headless core (ADR-0012). No writes, no 16th node.
- Starting camera is fully zoomed out.
- Instrumentation board (Kanban-style) sits high on the back wall, under the Factory floor title in the overview.

## Run locally

```bash
cd src/recertia/console/factory-floor
npm install
npm run dev
```

Requires Node. Sample metrics are non-live.

The app lives entirely in this directory. Source components are under `src/`.
