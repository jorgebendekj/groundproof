# Progress

| Milestone | State | Notes |
|---|---|---|
| M0 repo/infra | Partial | Monorepo, Dockerfile, compose, CI, Makefile written. **`docker compose up` was never run** (no Docker daemon in the build sandbox). Health endpoint, lint, mypy, tests verified locally. GEV is a pinned reference, not vendored. |
| M1 plots + validation | Done | GeoJSON / zipped shapefile (reprojection) / CSV; repair, duplicate, overlap flags; 200-plot upload tested. |
| M2 cutoff | Done (mock) | Mock default; Whisp adapter written, untested live. |
| M3 monitoring | Done (offline) | S2 + S1 detectors on deterministic synthetic scenes; PNG before/after previews; daily worker + run-now. **Real STAC pixel reads not implemented.** Fixture geometry synthetic (D-10). |
| M4 review + tip-and-cue | Done | Quote -> admin approval (flag, budget, four-eyes) -> mock delivery -> decision; all audited. |
| M5 field evidence | Done (dev signing) | PWA + Ed25519-signed manifest + hash chain; tamper test. Real C2PA embedding untested. |
| M6 evidence packs | Done | JSON + PDF per plot/supplier, <1 s for demo supplier. |
| M7 GEV integration | Partial | Overlay (eo proxy, 3 layers, tour pack, strip script) syntax-checked only; standalone console + demo tour browser-tested. AlphaEarth not done. |
| M8 MCP + auth | Done | 4 tools tested via the REST API; roles + org scoping + audit tested. GEV tool-catalog registration not done. |

Verified here: `pytest` 21 passed, `ruff`, `mypy`, Playwright smoke (console tour + field login).
Live local run (fresh DB, real uvicorn): Alembic upgrade (12 tables), daily worker over 202 plots (~30 s), HTTP end-to-end as admin/analyst (quote->approve->deliver->confirm, audit trail), 202-plot supplier PDF in 0.5 s, real MCP stdio server via the MCP client SDK. Bugs found and fixed by that run: `api/alembic/` shadowed the alembic package (renamed `migrations/`); MCP SDK 2.x renamed FastMCP.
Not reachable from the build sandbox: Planetary Computer and Copernicus STAC (so real imagery untested), Docker daemon.
Next: run compose on a machine with Docker; wire GEV overlay; real STAC reads; replace demo polygon with a verified one.

## UX pass
Shared design system (`ui/ui.css`, light/dark, served at `/ui/`) used by the console and the field app. Console: sign-in with demo shortcuts, pan/zoom map with status filters, tabs (Plots, Review, Suppliers, Tasking, Upload) by role, toasts, loading/empty/error states, PDF/JSON downloads, field-partner assignment, user-paced guided tour. Field app: mobile-first 3-step capture flow, GPS quality hints, online/offline indicator, upload queue. `console/tests/smoke.spec.cjs` drives all of this in Chromium (desktop + iPhone 13) and passed; it also caught-by-review a scoring bug (fixed + regression test): scoring treated its own recomputed result as the baseline cutoff, so rejecting an alert left a plot "cleared".

## Pilot-readiness pass (go-to-market pack)
Added: pre-audit engine and reports (EN/PL/DE/ES), public intake `/request/`, delivery gate and 48 h SLA, sales pipeline (55 company-level targets), pilots and proposal PDF, pricing, user/org admin with forced password change, login throttle, optional SMTP, field app in EN/ES/PT, real Hansen cut-off adapter, synthetic-data guard, prod deploy files and backup script.
Verified: pytest (see below), ruff, mypy, Playwright `pilot.spec.cjs` (full pilot flow, phone layout, no console errors), field app in 3 locales, worker skips inbound orgs, backup core logic, Hansen adapter on live tiles.
Not verified: docker compose (both files), Alembic 0002 on PostgreSQL, SMTP sending, real Sentinel pixels, Whisp, C2PA, a real Claude call.

## Real imagery pass
Sentinel-2 (Earth Search) and Sentinel-1 RTC (Planetary Computer) now read for real, no keys; Hansen forest gate; detector hardened on live data. Verified: `make validate-real` (3/3 PASS), full API run on a real database in stac+hansen mode with DEMO_SEED=false, 75 tests. Still unverified: runs over many plots at scale (first-run time per plot is about 1.5 min uncached, 10 s cached), Whisp, C2PA, a real Claude call, docker compose.
