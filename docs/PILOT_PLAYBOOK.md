# Pilot playbook: from first email to a paid pilot

Source: the "EUDR Outreach Pack" (go-to-market research). Everything here is an *operating procedure for the platform as built*. Outputs are **evidence to support due diligence, not certification**: never write otherwise to a client.

## The offer in one picture
| Step | What the client gets | Price | Where in GroundProof |
|---|---|---|---|
| 1. Free pre-audit | 10-20 plots (anonymised OK): duplicates, metadata, 31 Dec 2020 cut-off pre-check, exceptions list, in 48 h | free | Console > Pre-audit, or public page `/request/` |
| 2. Paid pilot | 50-100 plots, same checks + monitoring | EUR 2,500 (<=50 plots) to EUR 6,000 (100), 30-50 % deposit (default 40 %) | Console > Pipeline > prospect > "Create pilot" (proposal PDF) |
| 3. Field verification | Signed GNSS/photo evidence for disputed plots | EUR 90/plot (60-150) | Field app `/field/` |
| 4. SAR resolution | Radar review of a disputed plot | EUR 400/case | Console > Plots |
| 5. Tier B platform | Ongoing monitoring + evidence packs | EUR 27k/yr (18-36k) | Pilot > "converted" |

Prices come from `.env` (`PILOT_*`, `FIELD_PLOT_EUR`, `SAR_CASE_EUR`, `TIER_B_YEAR_EUR`). Plots above 100 at EUR 50 each is **my assumption**, not from the research: change `PILOT_EXTRA_PLOT_EUR` to whatever you decide.

## Before you send a single email (checklist)
1. Re-check the legal claims in the pack against EUR-Lex / the Commission page: application date (30 Dec 2026 per the pack), Regulation (EU) 2025/2650 (who files the DDS), the TARIC code C716 date, Art. 6 authorised-representative wording. I could not verify these and the platform does not depend on them.
2. Keep the approved wording: "penalties defined under EUDR, including fines of up to at least 4 % of annual EU turnover, detention/confiscation of goods, or blocked deliveries". 4 % is a *maximum-fine floor*, not automatic. No em dashes. Never "certified" / "compliant" / "guaranteed".
3. The email templates are signed "Daniel Buda" in the pack. Change the signature in Console > Pipeline > Email templates (copy) to the real sender.
4. The pack's Polish originals were not supplied: the platform ships EN and DE templates. Have a native speaker check any Polish text.
5. Contacts: the platform holds company-level targets only (no personal data). Keep named contacts in your own CRM, not in this repo.
6. GDPR/ePrivacy: cold B2B email to named individuals needs a legitimate-interest assessment; include an unsubscribe line. Not legal advice.

## Run a free pre-audit (the 48-hour SOP)
**Inbound** (client fills `/request/`): a batch appears in Console > Pre-audit with status "Awaiting review" and a 48 h timer. Nothing is shown to the client yet.
**Outbound** (client sends a file by email): Console > Pre-audit > "New pre-audit", choose the organisation (or create one in Pipeline > Create workspace), upload GeoJSON / KML / Shapefile zip / CSV (lat, lon, optional producer, country, production_date, area_ha). Tick *Anonymise* if the client asked.
1. Open the batch. Read the verdict per plot (pass / review / fail) and the exception list. Findings are rule-based and each states its rule and parameters (see `docs/methods.md`).
2. Choose the report language (EN/PL/DE/ES) and check the PDF.
3. For "review"/"fail" plots decide the next step shown on the plot: SAR review, field evidence, or ask the supplier for corrected data.
4. Add a short human note, then **Deliver to client**. Staff delivery is a gate on purpose: a person reads every report before the client does.
5. Send the client the share link (Console > batch > "Copy client link") or the PDF. The link is an unguessable token and exposes only that batch.
6. Move the prospect to "Pre-audit sent" in Pipeline. Follow up in 2 days with the call script (Pipeline > Outreach kit).

If the 48 h timer is red: deliver what you have and say which checks are pending. Do not skip the review.

## 15-minute call
Script is in Console > Pipeline > Outreach kit (from the pack). Goal: agree the exception list, ask which supplier data they cannot get, offer the paid pilot of their real 50-100 plots with deposit.

## Start a paid pilot
1. Pipeline > prospect > Create workspace (gives a client login with a one-time temporary password; the client must change it on first login).
2. Create pilot (plots count, language): the quote uses the ladder above. Download the proposal PDF, send it, mark "deposit received" when paid (invoicing/payment is outside the platform).
3. Client uploads plots (Console > Suppliers) or you do it for them. The daily worker monitors them; alerts go to Review.
4. Disputed plots: field partner account (Admin > users > role field_partner) uses the field PWA; evidence is signed and appears on the plot. Export evidence packs (PDF/JSON) from the plot or supplier page.
5. End of pilot: Pipeline shows the usage estimate for the Tier B conversation.

## What the platform can and cannot claim today
- **Real data:** cut-off indicator from Hansen/UMD Global Forest Change (set `CUTOFF_ADAPTER=hansen`; free; 30 m; data to 2024; "loss" includes fire and plantation harvest). It is an *indicator for human review*.
- **Not yet real:** Sentinel-1/2 pixel reads (monitoring uses synthetic scenes until built on a machine with open internet), Whisp/Earth Engine, real C2PA certificate signing, ICEYE tasking. Do not sell these as live. The pilot offer (pre-audit, duplicates, metadata, cut-off indicator, exception list, field evidence) does not depend on them.
- Demo/mock values are **refused** when `DEMO_SEED=false`, so synthetic data cannot reach a client by accident.
