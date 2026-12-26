"""Sentinel-2 (optical) and Sentinel-1 (SAR) adapters: offline synthetic mode + STAC mode."""
from __future__ import annotations

from datetime import date
from typing import Any

import httpx
from shapely.geometry.base import BaseGeometry

from ..config import get_settings
from . import synthetic as syn
from .base import Asset, NotConfigured, Quote, TimeWindow, stac_item

S2_LICENCE: dict[str, Any] = {"can_display": True, "can_share": True, "user_limit": None}
ATTRIB = "Contains modified Copernicus Sentinel data"


class _SentinelBase:
    id = ""
    sensor = ""
    kind = ""
    collection = ""
    step = 5
    level = ""

    def __init__(self, mode: str | None = None, stac_url: str | None = None):
        s = get_settings()
        self.mode = mode or s.imagery_mode
        self.stac_url = stac_url or (s.stac_url_s1 if self.kind == "sar" else s.stac_url)

    # --- paid-only methods are not applicable ---
    def quote(self, aoi: BaseGeometry, window: TimeWindow, mode: str) -> Quote:
        return Quote(self.id, 0.0, 0, mode, notes="Free public data")

    def task(self, *a: Any, **k: Any) -> str:
        raise NotImplementedError(f"{self.id} is a public archive and cannot be tasked")

    def status(self, order_id: str) -> str:
        return "delivered"

    def search(self, aoi: BaseGeometry, start: date, end: date, **filters: Any) -> list[dict[str, Any]]:
        if self.mode == "stac":
            return self._stac_search(aoi, start, end, **filters)
        if not get_settings().synthetic_allowed:
            raise NotConfigured("Imagery is in offline (synthetic) mode, which is only allowed with DEMO_SEED=true. "
                                "Set IMAGERY_MODE=stac for real Sentinel data.")
        key = filters.get("plot_key", "plot")
        sc = syn.scenario_for(key, filters.get("props"))
        items = []
        for d in syn.acquisition_dates(start, end, self.step, 3 if self.kind == "optical" else 7):
            it = stac_item(f"{self.sensor}-{key}-{d:%Y%m%d}", "copernicus", self.sensor, syn.as_dt(d),
                           self.level, aoi, **S2_LICENCE,  # type: ignore[arg-type]
                            attribution=ATTRIB)
            it["properties"]["gp:synthetic"] = {"plot_key": key, "scenario": sc["scenario"],
                                                "clear_date": sc["clear_date"].isoformat()}
            if self.kind == "optical":
                it["properties"]["eo:cloud_cover"] = round(100 * syn.cloud_fraction(key, sc, d), 1)
            items.append(it)
        return items

    def _stac_search(self, aoi: BaseGeometry, start: date, end: date, **filters: Any) -> list[dict[str, Any]]:
        from .rasters import aoi_bbox
        url = self.stac_url.rstrip("/")
        body: dict[str, Any] = {"collections": [self.collection], "bbox": list(aoi_bbox(aoi)),
                                "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z", "limit": 100}
        if self.kind == "optical":
            body["query"] = {"eo:cloud_cover": {"lt": filters.get("max_cloud", 60)}}
        feats: list[dict[str, Any]] = []
        try:
            for _ in range(60):   # hard page cap: 6000 items
                r = httpx.post(f"{url}/search", json=body, timeout=60)
                r.raise_for_status()
                j = r.json()
                feats += j.get("features", [])
                nxt = next((ln for ln in j.get("links", []) if ln.get("rel") == "next"), None)
                if not nxt or not j.get("features"):
                    break
                body = {**body, **(nxt.get("body") or {})} if nxt.get("body") else body
                if not nxt.get("body"):
                    break
        except httpx.HTTPError as e:
            raise NotConfigured(f"STAC search failed ({url}): {type(e).__name__}: {e}") from e
        if self.kind == "sar":
            feats = _one_orbit(feats)
        for f in feats:
            f.setdefault("collection", self.collection)
            f["properties"].update({"provider": "copernicus", "sensor": self.sensor, "processing_level": self.level,
                                    "cost_eur": 0.0, "licence": S2_LICENCE, "attribution": ATTRIB})
        return sorted(feats, key=lambda f: f["properties"]["datetime"])

    def fetch(self, item: dict[str, Any], aoi: BaseGeometry) -> Asset:
        p = item["properties"]
        when = date.fromisoformat(p["datetime"][:10])
        syn_meta = p.get("gp:synthetic")
        if self.mode != "stac" and syn_meta:
            sc = {"scenario": syn_meta["scenario"], "clear_date": date.fromisoformat(syn_meta["clear_date"])}
            key = syn_meta["plot_key"]
            if self.kind == "optical":
                ndvi = syn.ndvi_scene(key, sc, when)
                cloudy = syn.cloud_mask(key, when, p.get("eo:cloud_cover", 0) / 100)
                return Asset(item["id"], "optical", syn.as_dt(when), {"NDVI": ndvi, "CLOUD": cloudy},
                             {"attribution": ATTRIB})
            return Asset(item["id"], "sar", syn.as_dt(when), syn.sar_scene(key, sc, when),
                         {"attribution": ATTRIB})
        if self.mode != "stac":
            raise NotConfigured("IMAGERY_MODE must be 'stac' to read real scenes")
        from . import rasters
        arrays = rasters.read_s2(item, aoi) if self.kind == "optical" else rasters.read_s1(item, aoi)
        return Asset(item["id"], self.kind, syn.as_dt(when), arrays,
                     {"attribution": ATTRIB, "source": "stac", "scene_cloud_cover": p.get("eo:cloud_cover")})


def _one_orbit(feats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """SAR backscatter is only comparable within one orbit geometry: keep the most frequent (direction, relative orbit)."""
    from collections import Counter
    key = lambda f: (f["properties"].get("sat:orbit_state"), f["properties"].get("sat:relative_orbit"))  # noqa: E731
    if not feats:
        return feats
    best = Counter(key(f) for f in feats).most_common(1)[0][0]
    return [f for f in feats if key(f) == best]


class Sentinel2Adapter(_SentinelBase):
    id, sensor, kind, collection, step, level = "sentinel-2", "S2", "optical", "sentinel-2-l2a", 5, "L2A"


class Sentinel1Adapter(_SentinelBase):
    id, sensor, kind, collection, step, level = "sentinel-1", "S1", "sar", "sentinel-1-rtc", 12, "RTC"
