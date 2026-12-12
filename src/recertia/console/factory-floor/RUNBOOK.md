# RUNBOOK — Factory Floor

## Local run
```bash
cd src/recertia/console/factory-floor
npm install
npm run dev
```
Open the URL Vite prints (default http://localhost:5173).

## After the alignment fix
- Restart the Vite server (or hard-reload) so the updated paint-wall.ts and FactoryCanvas.tsx are picked up.
- Wall text is now painted on the CanvasTexture; station names and metrics appear inside the colored card borders.
- Floor is framed lower in the viewport.

## Verification checklist
- [ ] Title and summary sit in the header strip, not overlapping cards.
- [ ] Every station id + failureClass + soakGate appears inside its card rectangle.
- [ ] Floor plane sits lower in the browser window than the previous screenshot.
- [ ] Floor station boxes and lamps still visible with their labels.
