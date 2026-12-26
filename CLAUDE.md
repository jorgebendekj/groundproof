# GroundProof

Platform for EU buyers to verify supplier plots (Brazil/Paraguay/Bolivia) were not deforested after 31 Dec 2020 (EUDR), monitor them with Sentinel-1/2, resolve doubt with signed field evidence, export evidence packs. Outputs are "evidence to support due diligence", not certification: keep that wording in UI/exports.

## Layout
`api/` FastAPI (app/: geo, adapters/, analytics/, evidence/, ai/ (LLM + read-only toolbox), routers/, services, mcp_server) + tests; `workers/` daily scheduler; `intake/` public client pages (served at /request); `deploy/` prod compose+Caddy+backup; `console/standalone` demo console (served at /console), `console/overlay` + `console/scripts/setup-gev.sh` for God's Eye View; `field-app/` PWA (served at /field); `demo/`; `docs/` (DECISIONS, methods, PROGRESS, HANDOVER).

## Run / test
`make install && make test` (28 tests, ~2 min, demo test is slow) · `make lint` (ruff+mypy) · `make demo` (seed + serve :8000, console at /console/) · `make smoke` / `make smoke-pilot` (Playwright, server must run with demo data) · `make check-keys` · `docker compose up` (not verified, see PROGRESS).
Logins (DEMO_SEED): admin@example.com/change-me-admin, analyst@example.com/demo-analyst, buyer@example.com/demo-buyer, field@example.com/demo-field.

## Conventions
AI layer: offline by default; the AI only reads/explains/quotes, never writes state; supplier-provided text is untrusted (clip + fence); keep the disclaimer on every AI output.
Mock/offline is the default for everything needing keys; real adapters switch on only when configured and raise `NotConfigured` otherwise. Secrets only in `.env`. Every state change calls `audit()`. Roles enforced via `require()`; buyers are scoped to their organization. Results must be reproducible (store scene ids, algorithm_version, parameters). Log choices in docs/DECISIONS.md.

## Pilot rules
Pre-audit reports are delivered by a person (gate); mock/synthetic cut-off is refused unless DEMO_SEED=true; never store named contacts or the research doc's personal data in the repo; pricing lives in `.env`; real cut-off = `CUTOFF_ADAPTER=hansen` (CC BY 4.0, keep attribution).

## Licence rules
- God's Eye View: MIT covers code only; do not ship its non-commercial data (TeleGeography cables, Nepal flood pack), CCTV/ALPR layers or third-party basemaps without checking terms.
- Whisp: MIT; Google Earth Engine needs a paid licence for commercial use; mock adapter stays default.
- AlphaEarth embeddings: CC-BY 4.0; show "The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google DeepMind" wherever used (already in evidence packs).
- AGPL/GPL tools (OpenDroneMap, InSAR stacks): never import; separate service only, log the decision.
- Unsure licence: don't use it; list in HANDOVER.
- Supplier/plot data is buyer data: no third-party analytics, EU/local storage, log access.
