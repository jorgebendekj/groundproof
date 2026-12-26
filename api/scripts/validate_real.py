"""`make validate-real`: run three plots with known ground truth through the REAL imagery path.

Needs internet and: pip install -e "api[hansen]". No keys. Takes 1-5 minutes the first time (scenes are cached).
Ground truth comes from Hansen/UMD Global Forest Change (an independent dataset), Mato Grosso, Brazil:
  1. a ~15 ha block of dense forest cleared in 2022            -> must raise a clearing alert
  2. farmland already cleared before 2021                      -> must NOT alert (crop cycles are not deforestation)
  3. intact forest, no loss ever recorded                      -> must NOT alert
Sentinel-2 comes from the public Earth Search catalogue and Sentinel-1 radar from Planetary Computer (no keys). This does not prove accuracy at scale: it proves
the plumbing (search, windowed reads, cloud mask, offsets, forest gate, detector) works against real data.
"""
from __future__ import annotations

import os
import sys
from datetime import date

os.environ.setdefault("IMAGERY_MODE", "stac")
os.environ.setdefault("DEMO_SEED", "false")

from shapely.geometry import box, mapping  # noqa: E402

from app.adapters.cutoff import HansenAdapter  # noqa: E402
from app.adapters.sentinel import Sentinel1Adapter, Sentinel2Adapter  # noqa: E402
from app.adapters.synthetic import GRID  # noqa: E402
from app.analytics.monitoring import run_detectors  # noqa: E402
from app.services import fetch_assets  # noqa: E402

CASES = [
    ("cleared forest (2022)", box(-55.88775, -11.435, -55.88425, -11.4315), True),
    ("farmland (cleared before 2021)", box(-55.84, -11.435, -55.836, -11.4315), False),
    ("intact forest", box(-55.97625, -11.0035, -55.97275, -11.0), False),
]

if __name__ == "__main__":
    s2, s1 = Sentinel2Adapter(mode="stac"), Sentinel1Adapter(mode="stac")
    h = HansenAdapter()
    bad = 0
    for name, g, expect in CASES:
        try:
            items = []
            for a, b in ((date(2020, 5, 1), date(2020, 9, 30)), (date(2021, 5, 1), date(2023, 9, 30))):
                items += s2.search(g, a, b, max_cloud=60)
            a2 = fetch_assets(s2, items, g)
            items1 = s1.search(g, date(2020, 1, 1), date(2020, 12, 31)) + s1.search(g, date(2021, 1, 1), date(2023, 6, 30))
            a1 = fetch_assets(s1, items1, g)
            det = run_detectors(a2, a1, mapping(g), date(2021, 1, 1), forest=h.forest_mask(g, GRID))
            got = det.alert_type is not None
            ok = got == expect and (det.sar_corroborates == expect or not expect)   # radar must stay quiet when nothing happened
            print(f"{'PASS' if ok else 'FAIL'}  {name}: S2={len(a2)} S1={len(a1)} alert={det.alert_type} ha={det.clearing_ha} first_seen={det.first_seen} radar={det.sar_corroborates} ({det.sar_drop_db} dB)")
            bad += not ok
        except Exception as e:  # noqa: BLE001
            print(f"ERROR {name}: {type(e).__name__}: {e}")
            bad += 1
    sys.exit(1 if bad else 0)
