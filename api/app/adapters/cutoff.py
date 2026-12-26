"""Baseline EUDR cutoff check adapters (31 Dec 2020)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from ..config import get_settings
from . import synthetic as syn
from .base import NotConfigured

CUTOFF = "2020-12-31"


@dataclass
class CutoffResult:
    status: str            # compliant | at_risk | cleared_after_2020 | undetermined
    confidence: float
    columns: dict[str, Any]
    notes: list[str] = field(default_factory=list)
    adapter: str = ""
    inputs: list[str] = field(default_factory=list)


class CutoffAdapter(Protocol):
    id: str

    def check(self, plot_key: str, geometry: dict[str, Any], props: dict[str, Any]) -> CutoffResult: ...


class MockCutoffAdapter:
    """Deterministic fake. Emulates the *shape* of Whisp output; values are synthetic."""
    id = "mock-cutoff"

    def check(self, plot_key: str, geometry: dict[str, Any], props: dict[str, Any]) -> CutoffResult:
        sc = syn.scenario_for(plot_key, props)
        k = sc["scenario"]
        cleared = k == "cleared_post_2020"
        tcl = {"cleared_post_2020": 0.0, "partial_clearing": 55.0}.get(k, 0.0)
        cols = {
            "GFC_TC_2020": 87 if k in ("stable_forest", "cleared_post_2020", "partial_clearing") else 12,
            "JRC_GFC_2020": int(k in ("stable_forest", "cleared_post_2020", "partial_clearing")),
            "ESA_TC_2020": int(k != "stable_crop" and k != "cleared_pre_2020"),
            "GFC_loss_year_post2020": (sc["clear_date"].year if cleared else 0),
            "treecover_pct_loss": tcl,
            "data_source": "MOCK (synthetic, not Whisp output)",
        }
        notes = ["Mock adapter: synthetic values for demo/testing, not evidence."]
        if k == "cleared_post_2020":
            # A real tree-cover-loss product often lags; baseline sees forest in 2020 only.
            return CutoffResult("at_risk", 0.55, cols, notes + [
                "Forest cover in 2020 baseline; later change must come from monitoring."], self.id)
        if k == "partial_clearing":
            return CutoffResult("at_risk", 0.5, cols, notes + ["Forest in 2020 baseline"], self.id)
        if k == "cloudy_unknown":
            return CutoffResult("undetermined", 0.3, cols, notes + ["Conflicting/insufficient datasets"], self.id)
        if k == "cleared_pre_2020":
            return CutoffResult("compliant", 0.85, cols, notes + ["Non-forest already in 2020 baseline"], self.id)
        return CutoffResult("compliant", 0.9 if k == "stable_crop" else 0.8, cols, notes, self.id)


class WhispAdapter:
    """Real adapter. Requires `openforis-whisp` and Google Earth Engine credentials."""
    id = "whisp"

    def __init__(self) -> None:
        s = get_settings()
        if not s.gee_service_account_json:
            raise NotConfigured("GEE_SERVICE_ACCOUNT_JSON is not set; Whisp needs Earth Engine credentials")
        try:
            import openforis_whisp  # noqa: F401
        except ImportError as e:
            raise NotConfigured("Install the 'real' extras: pip install openforis-whisp") from e

    def check(self, plot_key: str, geometry: dict[str, Any], props: dict[str, Any]) -> CutoffResult:
        import ee  # type: ignore
        import openforis_whisp as whisp  # type: ignore
        s = get_settings()
        ee.Initialize(ee.ServiceAccountCredentials(None, s.gee_service_account_json))
        fc = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"plotId": plot_key}, "geometry": geometry}]}
        df = whisp.whisp_formatted_stats_geojson_to_df(fc)  # one row per plot, risk columns included
        row = df.iloc[0].to_dict()
        risk = str(row.get("risk_pcrop") or row.get("risk_timber") or "").lower()
        status = {"low": "compliant", "more_info_needed": "undetermined", "high": "at_risk"}.get(risk, "undetermined")
        conf = {"compliant": 0.8, "undetermined": 0.3, "at_risk": 0.6}[status]
        return CutoffResult(status, conf, {k: _py(v) for k, v in row.items()},
                            [f"Whisp risk flag: {risk or 'n/a'}"], self.id)


def _py(v: Any) -> Any:
    try:
        return v.item()
    except AttributeError:
        return v


HANSEN_ATTRIBUTION = ("Hansen/UMD/Google/USGS/NASA, Global Forest Change (University of Maryland), "
                      "CC BY 4.0. Tree-cover loss is an indicator for review, not a legal finding of deforestation.")
POST_CUTOFF_FIRST_LOSSYEAR = 21  # lossyear band: value N means calendar year 2000+N; 21 = 2021


def _tile_name(top: int, left: int) -> str:
    return f"{abs(top):02d}{'N' if top >= 0 else 'S'}_{abs(left):03d}{'E' if left >= 0 else 'W'}"


def hansen_tiles(minx: float, miny: float, maxx: float, maxy: float) -> list[tuple[int, int]]:
    """10x10 degree tiles (top, left) intersecting the box. Tiles are named by their upper-left corner."""
    import math
    lefts = range(math.floor(minx / 10) * 10, math.floor(maxx / 10) * 10 + 1, 10)
    tops = range(math.ceil(maxy / 10) * 10, math.ceil(miny / 10) * 10 - 1, -10)
    return [(t, left) for t in tops for left in lefts]


class HansenAdapter:
    """REAL cut-off indicator from the public Hansen Global Forest Change dataset (CC BY 4.0), read straight from
    Google Cloud Storage with windowed GeoTIFF reads. No account or API key. Needs `rasterio`
    (pip install -e "api[hansen]"). Limits: 30 m pixels, data ends with the release year (see hansen_version),
    'loss' includes fire and plantation harvest, and forest means >= hansen_tree_cover_pct canopy in 2000."""
    id = "hansen-gfc"

    def __init__(self, reader: Any = None) -> None:
        s = get_settings()
        if reader is None:
            try:
                import rasterio  # noqa: F401
            except ImportError as e:
                raise NotConfigured("Install rasterio: pip install -e \"api[hansen]\"") from e
        self.version = s.hansen_version
        self.base = f"{s.hansen_base_url.rstrip('/')}/{self.version}"
        self.tc_min = s.hansen_tree_cover_pct
        self.min_loss_ha = s.hansen_min_loss_ha
        self._reader = reader or self._read

    @property
    def data_end_year(self) -> int:
        import re
        m = re.search(r"GFC-(\d{4})", self.version)
        return int(m.group(1)) if m else 2023

    def _read(self, layer: str, tile: str, bounds: tuple[float, float, float, float],
              out_shape: tuple[int, int] | None = None) -> tuple[Any, Any]:
        import rasterio
        from rasterio.enums import Resampling
        from rasterio.windows import from_bounds
        url = f"/vsicurl/{self.base}/Hansen_{self.version}_{layer}_{tile}.tif"
        with rasterio.Env(GDAL_HTTP_MAX_RETRY=3, GDAL_HTTP_RETRY_DELAY=1, CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                          GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT=30), rasterio.open(url) as ds:
            w = from_bounds(*bounds, transform=ds.transform).round_offsets().round_lengths()
            w = rasterio.windows.Window(w.col_off, w.row_off, max(1, w.width), max(1, w.height))
            if out_shape:
                return ds.read(1, window=w, out_shape=out_shape, resampling=Resampling.nearest), ds.window_transform(w)
            return ds.read(1, window=w), ds.window_transform(w)

    def forest_mask(self, aoi: Any, grid: int) -> Any:
        """grid x grid bool mask over the plot bounding box: was this pixel forest at the cut-off date?
        (>= tree-cover threshold in 2000 and no loss recorded 2001-2020). Used to stop seasonal crop swings on
        land that was already agricultural from being reported as post-2020 deforestation."""
        import numpy as np
        minx, miny, maxx, maxy = aoi.bounds
        if aoi.geom_type == "Point" or maxx - minx < 1e-6 or maxy - miny < 1e-6:
            minx, miny, maxx, maxy = minx - 0.0005, miny - 0.0005, maxx + 0.0005, maxy + 0.0005
        out = np.zeros((grid, grid), bool)
        for top, left in hansen_tiles(minx, miny, maxx, maxy):
            b = (max(minx, left), max(miny, top - 10), min(maxx, left + 10), min(maxy, top))
            if b[0] >= b[2] or b[1] >= b[3]:
                continue
            c0, c1 = round((b[0] - minx) / (maxx - minx) * grid), round((b[2] - minx) / (maxx - minx) * grid)
            r0, r1 = round((maxy - b[3]) / (maxy - miny) * grid), round((maxy - b[1]) / (maxy - miny) * grid)
            if c1 <= c0 or r1 <= r0:
                continue
            tile = _tile_name(top, left)
            ly, _ = self._reader("lossyear", tile, b, (r1 - r0, c1 - c0))
            tc, _ = self._reader("treecover2000", tile, b, (r1 - r0, c1 - c0))
            out[r0:r1, c0:c1] = (tc >= self.tc_min) & ~((ly >= 1) & (ly < POST_CUTOFF_FIRST_LOSSYEAR))
        return out

    def check(self, plot_key: str, geometry: dict[str, Any], props: dict[str, Any]) -> CutoffResult:
        import numpy as np
        from rasterio.features import geometry_mask
        from shapely.geometry import shape
        g = shape(geometry)
        minx, miny, maxx, maxy = g.bounds
        if g.geom_type == "Point":
            minx, miny, maxx, maxy = minx - 1.3e-4, miny - 1.3e-4, maxx + 1.3e-4, maxy + 1.3e-4
        lat = (miny + maxy) / 2
        px_ha = (0.00025 * 111_320.0) ** 2 * float(np.cos(np.radians(lat))) / 10_000.0
        area_px = forest_px = post_px = pre_px = 0
        tiles_used: list[str] = []
        try:
            for top, left in hansen_tiles(minx, miny, maxx, maxy):
                b = (max(minx, left), max(miny, top - 10), min(maxx, left + 10), min(maxy, top))
                if b[0] >= b[2] or b[1] >= b[3]:
                    continue
                tile = _tile_name(top, left)
                ly, tr = self._reader("lossyear", tile, b)
                tc, _ = self._reader("treecover2000", tile, b)
                shp = ly.shape
                m = geometry_mask([g.__geo_interface__], out_shape=shp, transform=tr, invert=True, all_touched=False)
                if not m.any():
                    m = geometry_mask([g.__geo_interface__], out_shape=shp, transform=tr, invert=True, all_touched=True)
                forest = m & (tc >= self.tc_min)
                area_px += int(m.sum())
                forest_px += int(forest.sum())
                post_px += int((forest & (ly >= POST_CUTOFF_FIRST_LOSSYEAR)).sum())
                pre_px += int((forest & (ly >= 1) & (ly < POST_CUTOFF_FIRST_LOSSYEAR)).sum())
                tiles_used.append(tile)
        except NotConfigured:
            raise
        except Exception as e:  # noqa: BLE001  network/GDAL trouble must never look like "compliant"
            return CutoffResult("undetermined", 0.0, {"error": f"{type(e).__name__}: {e}"[:300], "data_source": self.id},
                                [f"Hansen data could not be read ({type(e).__name__}); result is inconclusive"], self.id)
        end = self.data_end_year
        cols: dict[str, Any] = {
            "data_source": f"Hansen GFC {self.version}", "tiles": tiles_used, "pixel_ha": round(px_ha, 4),
            "plot_pixels": area_px, "forest_2000_ha": round(forest_px * px_ha, 3),
            "loss_2021_on_ha": round(post_px * px_ha, 3), "loss_2001_2020_ha": round(pre_px * px_ha, 3),
            "tree_cover_threshold_pct": self.tc_min, "data_end_year": end, "attribution": HANSEN_ATTRIBUTION}
        notes = [f"Hansen Global Forest Change {self.version}: tree-cover loss through {end} (30 m). "
                 f"Loss in {end + 1}+ is not covered; monitoring must close that gap."]
        if area_px == 0:
            return CutoffResult("undetermined", 0.0, cols, notes + ["Plot is smaller than one pixel"], self.id)
        if area_px < 4:
            notes.append(f"Tiny plot ({area_px} pixel(s) at 30 m): low spatial confidence")
        loss_ha = post_px * px_ha
        if loss_ha >= self.min_loss_ha:
            conf = 0.8 if loss_ha >= 1.0 else 0.6
            return CutoffResult("at_risk", conf, cols, notes + [
                f"Tree-cover loss of about {loss_ha:.2f} ha detected after 31 Dec 2020 on land with "
                f">= {self.tc_min}% tree cover in 2000. May be fire or plantation harvest: review."], self.id)
        if forest_px / area_px < 0.1:
            return CutoffResult("compliant", 0.8, cols, notes + [
                f"Little tree cover in the 2000 baseline (< {self.tc_min}% on most of the plot); no loss after 2020"],
                self.id)
        return CutoffResult("compliant", 0.75, cols, notes + [
            f"Tree cover in the 2000 baseline; no tree-cover loss detected from 2021 to {end}"], self.id)


def get_cutoff_adapter(name: str | None = None) -> CutoffAdapter:
    s = get_settings()
    name = name or s.cutoff_adapter
    if name == "whisp":
        return WhispAdapter()
    if name == "hansen":
        return HansenAdapter()
    if not s.synthetic_allowed:
        raise NotConfigured("No real cut-off data source is configured. Set CUTOFF_ADAPTER=hansen "
                            "(free, needs rasterio) or whisp. Synthetic values are only allowed in demo mode.")
    return MockCutoffAdapter()
