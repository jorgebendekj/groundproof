# Detector methods and limits

All results record `algorithm_version` (`gp-1.0.0`), parameters and input scene IDs; same inputs give the same outputs.

## Cutoff check (baseline)
Adapter returns a status + confidence + dataset columns. `MockCutoffAdapter`: deterministic synthetic. `WhispAdapter`: runs Whisp (needs Earth Engine) and maps its risk flag (`low`->compliant, `more_info_needed`->undetermined, `high`->at_risk). *Limit:* the column mapping is a first guess, untested live; Whisp datasets lag and cannot see clearing after their last update, which is what monitoring is for.

## Sentinel-2 optical detector
1. Skip scenes with > 40% plot-level cloud (SCL-derived mask; offline mode simulates it).
2. Baseline: per-pixel median NDVI of cloud-free 2020 scenes within +-30 days of the same day-of-year (seasonal, so crop cycles do not trigger).
3. Pixel flagged when `baseline - NDVI > 0.25` and `NDVI < 0.5` (`NDVI_DROP_THRESHOLD`).
4. Change is confirmed after 2 consecutive clear observations (persistence); area = flagged pixels x pixel area, must reach `MIN_CLEARING_HA` (0.5; for tiny plots a 25% fraction rule).
*Limits:* haze/shadows, burn scars, flooding and harvest of perennial crops can mimic loss; plantations (tree crops) are not distinguished from forest; 10 m pixels miss clearings < ~0.1 ha; no minimum-canopy definition (FAO forest) is applied.

## Sentinel-1 radar detector
Baseline = median VV/VH (dB) of 2020 scenes within +-45 days of the same day-of-year. Pixel flagged when VH drops > `SAR_DROP_DB` (3 dB) and VV drops > half of that; persistence of 2 acquisitions; same area rule. *Limits:* speckle (no multi-temporal filtering yet), soil-moisture and rain effects, flooded vegetation; no terrain correction in the offline model.

## Fusion and confidence
Optical hit: 0.65, +0.20 if radar corroborates, +0.10 if >=3 hits (cap 0.95). Radar-only (optical cloudy or no hit): 0.50, alert type `clearing_sar_only`. Auto-status: confidence >= 0.8 -> `cleared_after_2020`; lower -> `at_risk`. Analyst decisions override (confirm -> `cleared_after_2020` 0.97; reject removes the alert from scoring). Weights are heuristics, not calibrated against ground truth.

## Offline synthetic world
Scenarios (stable crop, stable forest, cleared post-2020, partial clearing, cloudy/unknown, cleared pre-2020) derive from plot properties or a hash of the plot id. It validates the pipeline, **not** the accuracy of the detectors on real imagery.

## Pre-audit rules (`preaudit-1.0`, `api/app/analytics/preaudit.py`)
Run per batch (10-50 plots). Each finding: code, severity (fail / review / info), message, parameters. Verdict = worst severity (fail, review, else pass).
- Geometry: `GEOM_INVALID`, `GEOM_REPAIRED`, `FEW_VERTICES`, `SYNTHETIC_SHAPE` (circularity >=0.95 with >=12 vertices, or a perfect square), `LOW_PRECISION` (<6 decimals), `TINY_AREA` (<0.1 ha), `HUGE_AREA` (>5000 ha).
- EUDR form: `POINT_TOO_LARGE` (a plot of >=4 ha given as a point), `POINT_NO_AREA`.
- Location: `COUNTRY_MISMATCH`, `COORD_SWAPPED` (country bounding boxes: coarse, can miss border cases).
- Duplicates (STRtree index): `DUPLICATE` (IoU >=0.95), `OVERLAP_HIGH` (>=50 % of the smaller plot, fail), `OVERLAP_LOW` (>=10 %, review); flagged across suppliers too.
- Metadata: `MISSING_META` (producer, country, production date), `AREA_MISMATCH` (declared vs computed area >25 %).
- Cut-off: `CUTOFF_RISK`, `CUTOFF_UNDETERMINED` from the configured cut-off adapter.
Escalation hint: `sar` when the cut-off signal is ambiguous (confidence <0.8) and no dispute exists; `field` for disputes, duplicates, high overlap, coordinate problems, point too large, cut-off risk or synthetic shapes. All thresholds are in `PARAMS` and stored with each batch for reproducibility. They are starting values, not calibrated on real data.

## Cut-off with Hansen GFC (`CUTOFF_ADAPTER=hansen`)
Reads `lossyear` and `treecover2000` windows (10x10 degree tiles, 30 m) of the Hansen/UMD/Google/USGS/NASA Global Forest Change release set in `HANSEN_VERSION`. Pixels of the plot with tree cover >= `HANSEN_TREE_COVER_PCT` (default 30 %) in 2000 and `lossyear` >= 21 (2021 onwards) are counted as post-cut-off loss. >= ~0.09 ha (about one pixel) => `at_risk` (confidence 0.6, or 0.8 from 1 ha); otherwise `compliant` (0.75-0.8). Read errors, missing tiles and sub-pixel plots => `undetermined`, confidence 0. Limits: data ends with the release year; loss includes fire and plantation harvest; 30 m cannot resolve plots under ~1 ha; forest definition differs from the EUDR definition (FAO, 10 % canopy, 0.5 ha). Treat as a screening indicator. Verified live on real tiles (intact forest: no loss; frontier area: loss; tile-edge plot spanning two tiles handled; ocean: undetermined). CC BY 4.0 attribution is stored with each result.

## Real imagery (`IMAGERY_MODE=stac`)
- **Sentinel-2 L2A** from Earth Search (public COGs). Per scene, only a window over the plot bounding box is read and resampled to the same 32x32 grid the synthetic world uses (average when downsampling, nearest for small plots and the SCL mask). NDVI = (NIR-Red)/(NIR+Red). Reflectance offset: none when `earthsearch:boa_offset_applied` is true, otherwise the `raster:bands` offset (Planetary Computer). NDVI saturated near 1.0 or negative reflectance sums are refused (wrong scaling must fail, not produce numbers). Cloud = SCL classes 0,1,3,8,9,10 or nodata.
- **Sentinel-1 RTC** from Planetary Computer (anonymous SAS token), linear gamma0 power to dB. Only the most frequent (orbit direction, relative orbit) is used because backscatter is only comparable within one geometry. Scenes covering under half of the plot are rejected.
- **Forest gate** (`FOREST_GATE=true`): pixels count only if they were forest at the cut-off (Hansen tree cover >= 30 % in 2000 and no loss 2001-2020). Without it, crop cycles on land that was already farmland produced false alarms (seen in the live test). The gate used is stored in the alert parameters.
- **Persistence** counts distinct acquisition dates (catalogues list reprocessed duplicates of the same pass; counting them faked "confirmation": seen in the live test).
- Baseline is the 2020 seasonal median (same time of year, +/-30 days optical, +/-45 days radar). Evaluation starts 2021-01-01. Scenes are cached per plot geometry (`storage/cache`), so daily runs read only new scenes.
- Known limits: 10 m optical pixels and a 0.5 ha minimum clearing; burning-season smoke and thin cirrus can survive SCL; plantations/regrowth and selective logging are not distinguished; the Hansen forest definition differs from EUDR's. Alerts are for human review.
