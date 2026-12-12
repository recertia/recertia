# TRACEABILITY — 2D Instrumentation Panel

| Plan Item / Invariant | Code Location | Verification | Result | Status |
|-----------------------|---------------|--------------|--------|--------|
| Entire viewport is the instrumentation panel (no factory floor) | FactoryCanvas.tsx: root div height 100%, grid of cards | Visual: no 3D scene, no floor boxes | Pure CSS layout | PASS |
| 2D only; Three.js removed | package.json dependencies (no three); FactoryCanvas.tsx imports only React + stations | npm ls / build | three removed | PASS |
| Cards show all Station metrics | StationCard renders failureClass, soakGate, canary, causalLift, activity, library | Inspect rendered cards | All six fields present | PASS |
| Health coloring preserved | HEALTH_COLOR map; border + title color | escalate red, watch orange, ok green | Matches prior scheme | PASS |
| Summary bar present | SummaryBar counts escalate/watch/ok + soak + canaries | Header shows counts | Present | PASS |
| Sample data only; no live writes | stations.ts STATIONS constant | No fetch / no POST | View-only | PASS |
| Factory-floor assets still packaged | pyproject.toml package-data includes console/factory-floor/**/* | wheel/sdist tests | Included | PASS |

**Notes:** Factory floor geometry and CSS2D overlays removed. Panel fills the viewport with a 5×3 grid. Additional metrics surfaced because space is now available.
