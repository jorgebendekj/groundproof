"""Real Sentinel pixel reading (windowed COG reads, no full-scene downloads).

Output matches the synthetic world exactly (GRID x GRID arrays over the plot bounding box, see
analytics/monitoring.plot_pixel_mask), so detectors are identical in offline and real mode.
Sentinel-2 L2A: NDVI from red/nir with the BOA offset applied, cloud mask from SCL.
Sentinel-1: VV/VH in dB (Planetary Computer RTC, linear gamma0 power converted to dB).
Per-scene results are cached on disk so each scene is read once per plot geometry.
"""
from __future__ import annotations

import hashlib
import io
import threading
import time
from typing import Any

import httpx
import numpy as np
from shapely.geometry.base import BaseGeometry

from .. import storage
from ..config import get_settings
from .base import NotConfigured
from .synthetic import GRID

SCL_CLOUD = {0, 1, 3, 8, 9, 10}           # no data, saturated, cloud shadow, medium/high cloud, cirrus
ASSET_NAMES = {"red": ("red", "B04"), "nir": ("nir", "B08"), "scl": ("scl", "SCL"),
               "vv": ("vv", "VV"), "vh": ("vh", "VH")}
_sas: dict[str, tuple[str, float]] = {}
_sas_lock = threading.Lock()


def asset_of(item: dict[str, Any], key: str) -> dict[str, Any]:
    assets = item.get("assets", {})
    for n in ASSET_NAMES[key]:
        if n in assets:
            return assets[n]  # type: ignore[no-any-return]
    raise NotConfigured(f"STAC item {item.get('id')} has no '{key}' asset (looked for {ASSET_NAMES[key]})")


def sign_href(href: str, collection: str) -> str:
    """Planetary Computer blobs need a short-lived SAS token (free, anonymous; a key only raises rate limits)."""
    if "blob.core.windows.net" not in href or "?" in href:
        return href
    with _sas_lock:
        tok = _sas.get(collection)
        if not tok or tok[1] < time.time() + 120:
            s = get_settings()
            hdr = {"Ocp-Apim-Subscription-Key": s.pc_subscription_key} if s.pc_subscription_key else {}
            r = httpx.get(f"https://planetarycomputer.microsoft.com/api/sas/v1/token/{collection}", headers=hdr, timeout=30)
            r.raise_for_status()
            j = r.json()
            tok = (j["token"], time.time() + 1800)
            _sas[collection] = tok
    return f"{href}?{tok[0]}"


def aoi_bbox(aoi: BaseGeometry) -> tuple[float, float, float, float]:
    minx, miny, maxx, maxy = aoi.bounds
    if aoi.geom_type == "Point" or (maxx - minx) < 1e-6 or (maxy - miny) < 1e-6:
        return minx - 0.0005, miny - 0.0005, maxx + 0.0005, maxy + 0.0005
    return minx, miny, maxx, maxy


def read_band(href: str, bbox: tuple[float, float, float, float], *, categorical: bool = False,
              shape: tuple[int, int] = (GRID, GRID)) -> np.ndarray:
    """Read one band over bbox (lon/lat), resampled to GRID x GRID. Out-of-scene pixels are 0 (nodata)."""
    import rasterio
    from pyproj import Transformer
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.tiff",
                      GDAL_HTTP_MAX_RETRY=3, GDAL_HTTP_RETRY_DELAY=1, GDAL_HTTP_TIMEOUT=45), rasterio.open(href) as ds:
        tr = Transformer.from_crs(4326, ds.crs, always_xy=True)
        xs, ys = zip(*(tr.transform(x, y) for x in (bbox[0], bbox[2]) for y in (bbox[1], bbox[3])), strict=True)
        w = from_bounds(min(xs), min(ys), max(xs), max(ys), transform=ds.transform)
        small = min(abs(w.width), abs(w.height)) < min(shape)
        rs = Resampling.nearest if (categorical or small) else Resampling.average
        return ds.read(1, window=w, out_shape=shape, resampling=rs, boundless=True, fill_value=0)  # type: ignore[no-any-return]


def _offset(item: dict[str, Any], asset: dict[str, Any]) -> float:
    if item.get("properties", {}).get("earthsearch:boa_offset_applied"):
        return 0.0   # Earth Search already shifted the pixel values; raster:bands still lists the legacy offset
    rb = (asset.get("raster:bands") or [{}])[0]
    return float(rb.get("offset", 0.0))   # Planetary Computer: original ESA values, offset declared in STAC


def _cache_key(kind: str, item_id: str, bbox: tuple[float, ...]) -> str:
    h = hashlib.sha1(f"{kind}|{item_id}|{[round(v, 6) for v in bbox]}".encode()).hexdigest()[:20]
    return f"cache/{kind}/{h}.npz"


def _cached(key: str) -> dict[str, np.ndarray] | None:
    try:
        return dict(np.load(io.BytesIO(storage.get(key))))
    except Exception:  # noqa: BLE001  missing/corrupt cache is just a miss
        return None


def _store(key: str, **arrs: np.ndarray) -> None:
    b = io.BytesIO()
    np.savez_compressed(b, **arrs)  # type: ignore[arg-type]
    storage.put(key, b.getvalue())


def read_s2(item: dict[str, Any], aoi: BaseGeometry, reader: Any = None) -> dict[str, np.ndarray]:
    """-> {"NDVI": float32 GRIDxGRID, "CLOUD": bool GRIDxGRID}."""
    rd = reader or read_band
    bbox = aoi_bbox(aoi)
    key = _cache_key("s2", item["id"], bbox)
    if (c := _cached(key)) is not None:
        return c
    a_red, a_nir, a_scl = asset_of(item, "red"), asset_of(item, "nir"), asset_of(item, "scl")
    coll = item.get("collection", "sentinel-2-l2a")
    red = rd(sign_href(a_red["href"], coll), bbox).astype("float32")
    nir = rd(sign_href(a_nir["href"], coll), bbox).astype("float32")
    scl = rd(sign_href(a_scl["href"], coll), bbox, categorical=True)
    nodata = (red == 0) & (nir == 0)
    off = _offset(item, a_red)
    r, n = red * 1e-4 + off, nir * 1e-4 + off
    valid = ~nodata
    if valid.any() and float(((n + r) <= 0)[valid].mean()) > 0.05:
        raise ValueError(f"{item['id']}: reflectance scaling looks wrong (negative sums); refusing to compute NDVI")
    with np.errstate(all="ignore"):
        ndvi = np.where((n + r) > 0, (n - r) / (n + r), 0.0).astype("float32")
    cloud = np.isin(scl, list(SCL_CLOUD)) | nodata
    if valid.any() and float((ndvi[valid] > 0.97).mean()) > 0.5:
        raise ValueError(f"{item['id']}: NDVI saturated near 1.0 (reflectance offset probably wrong); refusing")
    ndvi = np.clip(ndvi, -1, 1)
    _store(key, NDVI=ndvi, CLOUD=cloud)
    return {"NDVI": ndvi, "CLOUD": cloud}


def read_s1(item: dict[str, Any], aoi: BaseGeometry, reader: Any = None) -> dict[str, np.ndarray]:
    """-> {"VV": dB, "VH": dB}. RTC assets are linear power; <=0 (no data) becomes the scene floor, flagged by NaN-free fill."""
    rd = reader or read_band
    bbox = aoi_bbox(aoi)
    key = _cache_key("s1", item["id"], bbox)
    if (c := _cached(key)) is not None:
        return c
    coll = item.get("collection", "sentinel-1-rtc")
    out: dict[str, np.ndarray] = {}
    for pol in ("vv", "vh"):
        lin = rd(sign_href(asset_of(item, pol)["href"], coll), bbox).astype("float32")
        if (lin > 0).mean() < 0.5:
            raise NotConfigured(f"Sentinel-1 scene {item['id']} covers less than half of the plot")
        with np.errstate(all="ignore"):
            db = 10 * np.log10(np.where(lin > 0, lin, np.nan))
        fill = float(np.nanmedian(db))
        out[pol.upper()] = np.where(np.isnan(db), fill, db).astype("float32")
    _store(key, **out)
    return out
