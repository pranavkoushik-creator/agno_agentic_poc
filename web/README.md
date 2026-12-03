# AyurVaidya web UI

Dependency-free single-page app (vanilla ES modules, inline SVG, no build step).
FastAPI serves this folder at `/ui/`; all API calls go to `/api/v1/...`.

- `index.html`, `css/app.css` — shell and design tokens (light + dark).
- `js/app.js` — shell, persona switcher, hash router. `js/api.js` — fetch wrapper (demo headers or bearer token). `js/ui.js` — safe DOM helper `h()`, toast, dialogs, tag input, charts.
- `js/views/` — `consult`, `monitor`, `clinician`, `dossier`, `safety`, `knowledge`, `governance`, `architecture`.

Routes: `#/consult[/<id>]`, `#/clinician[/<id>]`, `#/safety`, `#/knowledge`, `#/governance[?consult=<id>]`, `#/architecture`.

All dynamic text is inserted via `textContent`/text nodes (never `innerHTML`). Fonts load from Google Fonts and fall back to system fonts offline.
Quick syntax check: `for f in js/*.js js/views/*.js; do node --check $f; done`.
