# Accounts and keys: what you need to create, in order

Rule: secrets go only in the `.env` file on the machine that runs GroundProof. Never in chat, email or git. Run `make check-keys` (or `python api/scripts/check_keys.py`) after each step; it never prints values.

## Minimum to start pilots (all free except the server)
| # | What | Why | Where | `.env` | Cost |
|---|---|---|---|---|---|
| 1 | Strong secrets | login security | generate locally | `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `DEMO_SEED=false` | free |
| 2 | Real cut-off data AND real satellite monitoring | replaces all synthetic values | nothing to create: Hansen (CC BY 4.0), Sentinel-2 (Earth Search) and Sentinel-1 (Planetary Computer) are public | `CUTOFF_ADAPTER=hansen`, `IMAGERY_MODE=stac`, and `pip install -e "api[hansen]"` | free |
| 3 | Server + domain (EU) | clients need a link | any EU VPS (Hetzner, OVH, Scaleway...) + a domain/subdomain DNS A record | `DOMAIN`, `PUBLIC_BASE_URL` | ~5-15 EUR/month + domain |
| 4 | Email sender (SMTP) | invite/delivery emails (optional: you can copy-paste links by hand) | Resend, Brevo, Postmark, or your Google Workspace SMTP | `SMTP_HOST/PORT/USER/PASSWORD/FROM` | free tiers exist |

Step 1 details: `python3 -c "import secrets;print(secrets.token_urlsafe(48))"` for `JWT_SECRET`. Choose a long admin password in a password manager. If you ever pasted a password in a chat, change it (Console > Password).

Step 3 details (summary; full steps in `deploy/README.md`): create the VPS (Ubuntu 24.04, EU region), install Docker, point the domain at the server IP, copy `.env.production.example` to `.env`, run `docker compose -f deploy/docker-compose.prod.yml up -d --build`. Caddy gets the HTTPS certificate by itself. This path is **written but not executed** in my sandbox (no Docker): expect to fix small things on first start.

## Optional upgrades (switch on one at a time, `make check-keys` after each)
| What | Needed for | How |
|---|---|---|
| **Anthropic API key** | AI explanations/assistant with Claude | console.anthropic.com > API keys > create. `.env`: `ANTHROPIC_API_KEY`, `AI_PROVIDER=anthropic`. Facts about plots (not raw geometry) are sent to Anthropic: check your data terms first. |
| **Google Earth Engine** (service account) | Whisp (richer commodity risk columns) | cloud.google.com > new project > enable Earth Engine API > register the project for Earth Engine (commercial use needs a paid licence) > IAM > service account > JSON key. `.env`: `GEE_SERVICE_ACCOUNT_JSON=/path/key.json`, `CUTOFF_ADAPTER=whisp`, `pip install -e "api[real]"`. Untested live: test on 5 known plots before use. |
| **Planetary Computer key** | higher rate limits on Sentinel-1 (works without) | planetarycomputer.microsoft.com/account/request. `.env`: `PC_SUBSCRIPTION_KEY` |
| **Copernicus Data Space** account | not needed any more (Sentinel data already flows from the free catalogues above) | only if you later want the official CDSE archive |
| **NASA FIRMS key** | fire layer | firms.modaps.eosdis.nasa.gov/api/map_key | 
| **C2PA certificate** | trusted signing of field photos | buy from a C2PA-trusted CA. `.env`: `C2PA_CERT_PATH`, `C2PA_KEY_PATH`. Until then evidence is signed with a development key and labelled as such. |
| **ICEYE** | commercial SAR tasking | partner agreement with ICEYE. No real adapter exists yet. |
| **Google Workspace / Gmail** | sending outreach | not integrated: send the templates from your own mailbox. Platform does not send cold email. |

## Do NOT need
Stripe/payments (invoice manually), a database service (SQLite is enough for pilots, with nightly backup), Redis/MinIO (unused), Google Maps keys.

## Check that the real data path works (no keys): `make validate-real`
Runs three plots with known ground truth (a forest block cleared in 2022, farmland, intact forest) through the real Sentinel-2/Sentinel-1/Hansen path and prints PASS or FAIL. Needs internet and the `hansen` extra. First run takes a few minutes (scenes are cached afterwards). If your firewall is strict, allow: `earth-search.aws.element84.com`, `sentinel-cogs.s3.us-west-2.amazonaws.com`, `planetarycomputer.microsoft.com`, `sentinel1euwestrtc.blob.core.windows.net`, `storage.googleapis.com`.
