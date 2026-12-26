"""Pre-audit rules: what a due-diligence analyst would check on a supplier-polygon batch *before* a DDS is filed.

Pure functions, no DB. Every finding has a stable `code`, a `severity` (fail | review | info) and parameters so
messages can be rendered in several languages and results are reproducible (see PARAMS + RULES_VERSION).

Rules (all documented in docs/methods.md):
  geometry   GEOM_INVALID, GEOM_REPAIRED, FEW_VERTICES, SYNTHETIC_SHAPE, LOW_PRECISION, TINY_AREA, HUGE_AREA
  EUDR form  POINT_TOO_LARGE, POINT_NO_AREA   (Art. 2(28): plots >= 4 ha need a polygon)
  location   COUNTRY_MISMATCH, COORD_SWAPPED
  duplicate  DUPLICATE, OVERLAP_HIGH, OVERLAP_LOW (+ cross-supplier flag)
  metadata   MISSING_META, AREA_MISMATCH
  cut-off    CUTOFF_RISK, CUTOFF_UNDETERMINED (from the configured cut-off adapter)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from pyproj import Geod
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree

RULES_VERSION = "preaudit-1.0"
GEOD = Geod(ellps="WGS84")

PARAMS: dict[str, Any] = {
    "point_max_ha": 4.0,
    "duplicate_iou": 0.95,
    "overlap_high": 0.5,
    "overlap_low": 0.1,
    "tiny_ha": 0.1,
    "huge_ha": 5000.0,
    "area_mismatch_ratio": 0.25,
    "circularity_synthetic": 0.95,
    "min_circle_vertices": 12,
    "min_decimals": 6,
    "sar_confidence_below": 0.8,
}

# Rough country bounding boxes (minx, miny, maxx, maxy). Used only as a sanity check, with a safety margin.
COUNTRY_BBOX: dict[str, tuple[float, float, float, float]] = {
    "BR": (-74.2, -33.9, -34.7, 5.4), "PY": (-62.7, -27.7, -54.2, -19.2), "BO": (-69.7, -22.95, -57.4, -9.6),
    "CO": (-79.1, -4.3, -66.8, 13.5), "PE": (-81.4, -18.4, -68.6, 0.1), "AR": (-73.6, -55.1, -53.5, -21.7),
    "UY": (-58.5, -35.0, -53.0, -30.0), "EC": (-92.1, -5.1, -75.1, 1.5), "VE": (-73.4, 0.6, -59.7, 12.3),
    "GT": (-92.3, 13.7, -88.2, 17.9), "HN": (-89.4, 12.9, -83.1, 16.6), "NI": (-87.7, 10.7, -82.6, 15.1),
    "CR": (-86.0, 8.0, -82.5, 11.3), "MX": (-118.5, 14.5, -86.7, 32.8), "CI": (-8.7, 4.3, -2.4, 10.8),
    "GH": (-3.3, 4.7, 1.3, 11.2), "CM": (8.4, 1.6, 16.3, 13.2), "NG": (2.6, 4.2, 14.7, 13.9),
    "ID": (94.9, -11.2, 141.1, 6.2), "MY": (99.6, 0.8, 119.4, 7.4), "VN": (102.1, 8.4, 109.6, 23.4),
    "ET": (32.9, 3.3, 48.1, 14.9), "UG": (29.5, -1.5, 35.1, 4.3), "KE": (33.9, -4.8, 41.99, 5.1),
    "PL": (14.0, 48.9, 24.2, 55.0),
}

REQUIRED_META = {
    "producer": ("producer", "producer_name", "farmer", "farmer_name", "supplier", "owner"),
    "country": ("country", "country_code", "iso2"),
    "production_date": ("production_date", "harvest_date", "harvest_year", "harvest", "crop_year", "year"),
}
AREA_KEYS = ("area_ha", "area", "hectares", "ha", "declared_area_ha", "Area")


@dataclass
class Finding:
    code: str
    severity: str  # fail | review | info
    params: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "severity": self.severity, "params": self.params}


@dataclass
class PlotInput:
    ref: str                       # row reference inside the batch
    geometry: dict[str, Any] | None
    props: dict[str, Any]
    geom_status: str = "valid"     # from geo.validate_feature: valid | fixed | flagged | invalid
    geom_notes: list[str] = field(default_factory=list)
    supplier: str | None = None
    country: str | None = None
    cutoff: dict[str, Any] | None = None   # {"status","confidence"}


@dataclass
class PlotVerdict:
    ref: str
    verdict: str
    escalation: str
    findings: list[Finding]
    metrics: dict[str, Any]


def _area_ha(g: BaseGeometry) -> float:
    if g.geom_type in ("Point", "MultiPoint") or g.is_empty:
        return 0.0
    return abs(GEOD.geometry_area_perimeter(g)[0]) / 10_000.0


def _perimeter_m(g: BaseGeometry) -> float:
    return abs(GEOD.geometry_area_perimeter(g)[1])


def _coords(g: BaseGeometry) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type == "Point":
            out.append((p.x, p.y))
        else:
            out.extend((x, y) for x, y, *_ in p.exterior.coords)
            for i in p.interiors:
                out.extend((x, y) for x, y, *_ in i.coords)
    return out


def _decimals_ok(coords: list[tuple[float, float]], needed: int) -> bool:
    scale = 10 ** (needed - 1)  # at least one coordinate must need >= `needed` decimals
    return any(abs(v * scale - round(v * scale)) > 1e-6 for c in coords for v in c)


def _first(props: dict[str, Any], keys: tuple[str, ...]) -> Any:
    low = {str(k).lower(): v for k, v in props.items()}
    for k in keys:
        v = low.get(k.lower())
        if v not in (None, "", "null", "None"):
            return v
    return None


def _declared_area(props: dict[str, Any]) -> float | None:
    v = _first(props, AREA_KEYS)
    try:
        return float(str(v).replace(",", ".")) if v is not None else None
    except ValueError:
        return None


def _in_bbox(g: BaseGeometry, bbox: tuple[float, float, float, float], swap: bool = False) -> bool:
    minx, miny, maxx, maxy = g.bounds
    if swap:
        minx, miny, maxx, maxy = miny, minx, maxy, maxx
    bx0, by0, bx1, by1 = bbox
    m = 0.5  # degrees of tolerance for the rough boxes
    return bx0 - m <= minx and maxx <= bx1 + m and by0 - m <= miny and maxy <= by1 + m


def _synthetic_shape(g: BaseGeometry, area_ha: float) -> str | None:
    """Detect polygons that look drawn by software around a centroid rather than surveyed on the ground."""
    if g.geom_type != "Polygon" or area_ha <= 0:
        return None
    per = _perimeter_m(g)
    if per <= 0:
        return None
    circ = 4 * math.pi * (area_ha * 10_000.0) / (per * per)
    nv = len(g.exterior.coords) - 1
    if circ >= PARAMS["circularity_synthetic"] and nv >= PARAMS["min_circle_vertices"]:
        return "circle"
    if nv == 4:
        env = g.minimum_rotated_rectangle
        if env.area > 0 and g.area / env.area > 0.995:
            minx, miny, maxx, maxy = env.bounds
            w, h = maxx - minx, maxy - miny
            xs = sorted(c[0] for c in g.exterior.coords[:4])
            if h > 0 and 0.97 < w / h < 1.03 and abs(xs[0] - xs[1]) < 1e-9 and abs(xs[2] - xs[3]) < 1e-9:
                return "square"
    return None


def audit_batch(plots: list[PlotInput], params: dict[str, Any] | None = None) -> list[PlotVerdict]:
    P = {**PARAMS, **(params or {})}
    n = len(plots)
    findings: list[list[Finding]] = [[] for _ in range(n)]
    metrics: list[dict[str, Any]] = [{} for _ in range(n)]
    geoms: list[BaseGeometry | None] = []
    for p in plots:
        geoms.append(shape(p.geometry) if p.geometry else None)

    # ---- per-plot rules --------------------------------------------------------------------------------
    for i, (p, g) in enumerate(zip(plots, geoms, strict=True)):
        f = findings[i]
        if g is None or p.geom_status == "invalid":
            f.append(Finding("GEOM_INVALID", "fail", {"detail": "; ".join(p.geom_notes) or "no usable geometry"}))
            continue
        if p.geom_status == "fixed":
            f.append(Finding("GEOM_REPAIRED", "review", {"detail": "; ".join(p.geom_notes)}))
        a = _area_ha(g)
        metrics[i]["area_ha"] = round(a, 3) if g.geom_type != "Point" else None
        metrics[i]["geom_type"] = g.geom_type
        c = g.centroid
        metrics[i]["lat"], metrics[i]["lon"] = round(c.y, 6), round(c.x, 6)
        declared = _declared_area(p.props)
        metrics[i]["declared_ha"] = declared

        # EUDR geometry form
        if g.geom_type == "Point":
            if declared is not None and declared >= P["point_max_ha"]:
                f.append(Finding("POINT_TOO_LARGE", "fail", {"declared_ha": declared, "limit": P["point_max_ha"]}))
            elif declared is None:
                f.append(Finding("POINT_NO_AREA", "review", {"limit": P["point_max_ha"]}))
        else:
            nv = sum(len(x.exterior.coords) - 1 for x in getattr(g, "geoms", [g]))
            metrics[i]["vertices"] = nv
            if nv < 4:
                f.append(Finding("FEW_VERTICES", "fail", {"vertices": nv}))
            elif nv < 5 and a >= P["point_max_ha"]:
                f.append(Finding("FEW_VERTICES", "review", {"vertices": nv, "area_ha": round(a, 1)}))
            shp = _synthetic_shape(g, a)
            if shp:
                f.append(Finding("SYNTHETIC_SHAPE", "review", {"shape": shp}))
            if a < P["tiny_ha"]:
                f.append(Finding("TINY_AREA", "review", {"area_ha": round(a, 4)}))
            if a > P["huge_ha"]:
                f.append(Finding("HUGE_AREA", "review", {"area_ha": round(a, 0)}))
            if declared and a > 0 and abs(a - declared) / declared > P["area_mismatch_ratio"]:
                f.append(Finding("AREA_MISMATCH", "review", {"declared_ha": declared, "computed_ha": round(a, 2)}))
        if not _decimals_ok(_coords(g), P["min_decimals"]):
            f.append(Finding("LOW_PRECISION", "review", {"decimals": P["min_decimals"] - 1}))

        # location sanity
        cc = (p.country or str(_first(p.props, REQUIRED_META["country"]) or "")).upper()[:2]
        bbox = COUNTRY_BBOX.get(cc)
        if bbox and not _in_bbox(g, bbox):
            if _in_bbox(g, bbox, swap=True):
                f.append(Finding("COORD_SWAPPED", "fail", {"country": cc}))
            else:
                f.append(Finding("COUNTRY_MISMATCH", "fail", {"country": cc, "lat": metrics[i]["lat"],
                                                              "lon": metrics[i]["lon"]}))

        # metadata required for the DDS (Art. 9)
        missing = [k for k, keys in REQUIRED_META.items()
                   if _first(p.props, keys) is None and not (k == "producer" and p.supplier)
                   and not (k == "country" and p.country)]
        if missing:
            f.append(Finding("MISSING_META", "review", {"fields": missing}))

        # cut-off result from the adapter
        if p.cutoff:
            st, conf = p.cutoff.get("status"), float(p.cutoff.get("confidence") or 0)
            metrics[i]["cutoff_status"], metrics[i]["cutoff_confidence"] = st, round(conf, 2)
            if st in ("at_risk", "cleared_after_2020"):
                f.append(Finding("CUTOFF_RISK", "fail", {"status": st, "confidence": round(conf, 2)}))
            elif st == "undetermined":
                f.append(Finding("CUTOFF_UNDETERMINED", "review", {"confidence": round(conf, 2)}))

    # ---- batch rules: duplicates and overlaps (spatial index, so 5,000 plots stay fast) ------------------------
    idx = [i for i, g in enumerate(geoms) if g is not None and p_ok(plots[i])]
    polys = [geoms[i] for i in idx]
    tree = STRtree(polys) if polys else None
    pair_done: set[tuple[int, int]] = set()
    if tree is not None:
        for i in idx:
            gi = geoms[i]
            assert gi is not None
            for b_pos in tree.query(gi):
                j = idx[int(b_pos)]
                if j <= i or (i, j) in pair_done:
                    continue
                gj = geoms[j]
                assert gj is not None
                if gi.geom_type == "Point" or gj.geom_type == "Point":
                    if gi.equals(gj):
                        _dup(findings, plots, i, j, 1.0)
                        pair_done.add((i, j))
                    continue
                if not gi.intersects(gj):
                    continue
                inter = gi.intersection(gj).area
                union = gi.union(gj).area
                smaller = min(gi.area, gj.area)
                if smaller <= 0:
                    continue
                iou = inter / union if union else 0.0
                share = inter / smaller
                pair_done.add((i, j))
                if iou >= P["duplicate_iou"]:
                    _dup(findings, plots, i, j, iou)
                elif share >= P["overlap_high"]:
                    _ov(findings, plots, i, j, share, "OVERLAP_HIGH", "fail")
                elif share >= P["overlap_low"]:
                    _ov(findings, plots, i, j, share, "OVERLAP_LOW", "review")

    # ---- verdict + escalation ------------------------------------------------------------------------------
    out: list[PlotVerdict] = []
    for i, p in enumerate(plots):
        fl = findings[i]
        sev = {x.severity for x in fl}
        verdict = "fail" if "fail" in sev else ("review" if "review" in sev else "pass")
        out.append(PlotVerdict(p.ref, verdict, _escalation(fl, p, P), fl, metrics[i]))
    return out


def p_ok(p: PlotInput) -> bool:
    return p.geometry is not None and p.geom_status != "invalid"


def _dup(findings: list[list[Finding]], plots: list[PlotInput], i: int, j: int, iou: float) -> None:
    cross = bool(plots[i].supplier and plots[j].supplier and plots[i].supplier != plots[j].supplier)
    for a, b in ((i, j), (j, i)):
        findings[a].append(Finding("DUPLICATE", "fail", {"other": plots[b].ref, "iou": round(iou, 3),
                                                          "cross_supplier": cross}))


def _ov(findings: list[list[Finding]], plots: list[PlotInput], i: int, j: int, share: float,
        code: str, sev: str) -> None:
    cross = bool(plots[i].supplier and plots[j].supplier and plots[i].supplier != plots[j].supplier)
    for a, b in ((i, j), (j, i)):
        findings[a].append(Finding(code, sev, {"other": plots[b].ref, "share": round(share, 3),
                                               "cross_supplier": cross}))


def _escalation(fl: list[Finding], p: PlotInput, P: dict[str, Any]) -> str:
    """field = needs a person on the ground (price: field_plot_eur); sar = ambiguous optical signal that a
    radar re-analysis can resolve remotely (price: sar_case_eur). A plot that needs neither is 'none'."""
    codes = {x.code for x in fl}
    cut = p.cutoff or {}
    conf = float(cut.get("confidence") or 0)
    ambiguous = ("CUTOFF_RISK" in codes or "CUTOFF_UNDETERMINED" in codes) and conf < P["sar_confidence_below"]
    dispute = bool(codes & {"DUPLICATE", "OVERLAP_HIGH", "COORD_SWAPPED", "COUNTRY_MISMATCH", "POINT_TOO_LARGE"})
    if ambiguous and not dispute:
        return "sar"
    if dispute or "CUTOFF_RISK" in codes or "SYNTHETIC_SHAPE" in codes:
        return "field"
    return "none"


def summarize(verdicts: list[PlotVerdict]) -> dict[str, Any]:
    by_code: dict[str, int] = {}
    for v in verdicts:
        for f in v.findings:
            by_code[f.code] = by_code.get(f.code, 0) + 1
    n = len(verdicts)
    cnt = {k: sum(1 for v in verdicts if v.verdict == k) for k in ("pass", "review", "fail")}
    esc = {k: sum(1 for v in verdicts if v.escalation == k) for k in ("field", "sar")}
    return {"plots": n, **cnt, "escalate_field": esc["field"], "escalate_sar": esc["sar"],
            "dds_ready_pct": round(100 * cnt["pass"] / n, 1) if n else 0.0, "findings_by_code": by_code,
            "rules_version": RULES_VERSION}
