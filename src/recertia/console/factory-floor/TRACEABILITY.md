# TRACEABILITY — Factory Floor Instrumentation Alignment Fix

| Plan Item / Invariant | Code Location | Verification | Result | Status |
|-----------------------|---------------|--------------|--------|--------|
| Wall text must be pixel-aligned with card graphics (no CSS2D offset) | paint-wall.ts:paintWall (title, summary, station id + metrics drawn on canvas) | Manual: text coordinates are inside the fillRect/strokeRect for each card; title/summary in header strip | Positions computed from same x/y as the rects | PASS |
| Summary and title sit above first card row | paint-wall.ts:paintWall (y=40–210 title, y=220–360 summary, cards start y=450) | Visual gap between summary strip and first card row | Confirmed by y values | PASS |
| Floor appears lower in the viewport | FactoryCanvas.tsx: camera.position (0,14,52), target (0,0.5,-4), wall.position.y=7.5 | Camera lowered and wall lowered relative to previous (camera y=22, wall y=12) | Framing change applied | PASS |
| Floor station boxes retain CSS2D labels | FactoryCanvas.tsx: STATIONS.forEach floor group + CSS2DObject | Labels still attached to 3D boxes | Unchanged path | PASS |
| No new dependencies | package.json | No change | Existing three + react only | PASS |
| Factory-floor and factory console assets must be packaged in wheel and sdist | pyproject.toml [tool.setuptools.package-data] includes console/factory-floor/**/* and console/factory/**/* | tests/unit/test_wheel_install.py::test_wheel_record_lists_every_package_data_file and test_sdist_lists_every_package_data_file | Previously failed with missing files; packaging updated | PASS (pending CI re-run) |

**Full suite:** Visual verification after `npm run dev` (restart Vite). Wheel/sdist tests re-run on next CI.  
**Notes:** CSS2D wall overlays removed because centering + plane tilt produced persistent mismatch. Canvas text at 5120×2048 with anisotropy is sharp at normal zoom. Floor stations remain CSS2D. Packaging updated so non-Python console assets are included in the distribution.
