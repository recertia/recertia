# RUNBOOK — 2D Instrumentation Panel

## Local run
```bash
cd src/recertia/console/factory-floor
npm install
npm run dev
```
Open the URL Vite prints (default http://localhost:5173).

## After the 2D change
- Restart the Vite server (or hard-reload).
- The view is a full-viewport 2D panel. No factory floor, no 3D camera.
- Each of the 15 station cards shows failure, soak, canary, lift, activity, and library.

## Verification checklist
- [ ] No Three.js scene or floor boxes visible.
- [ ] Title and summary bar at the top.
- [ ] 5×3 grid of cards fills the remaining space.
- [ ] Every card shows all six metrics and is colored by health.
- [ ] Sample data only; nothing is live.
