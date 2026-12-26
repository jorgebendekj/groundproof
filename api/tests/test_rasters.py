"""Real-imagery code paths with injected readers (no network)."""
from datetime import date

import numpy as np
import pytest
from shapely.geometry import box

from app.adapters import rasters
from app.adapters.base import NotConfigured
from app.adapters.sentinel import Sentinel1Adapter, Sentinel2Adapter, _one_orbit
from app.adapters.synthetic import GRID
from app.config import get_settings
from app.services import fetch_assets

AOI = box(-55.0, -12.0, -54.99, -11.99)


def s2_item(i="S2A_X_20230615", assets=("red", "nir", "scl"), extra=None):
    a = {k: {"href": f"https://x/{k}.tif", **(extra or {})} for k in assets}
    return {"id": i, "collection": "sentinel-2-l2a", "properties": {"datetime": "2023-06-15T14:00:00Z"}, "assets": a}


def reader(red=1000, nir=4000, scl=4):
    def _r(href, bbox, categorical=False, shape=(GRID, GRID)):
        v = {"red.tif": red, "nir.tif": nir, "scl.tif": scl}[href.rsplit("/", 1)[1]]
        return np.full((GRID, GRID), v, dtype="uint16")
    return _r


@pytest.fixture(autouse=True)
def _storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path))


def test_s2_ndvi_and_cloud_mask():
    r = rasters.read_s2(s2_item("a"), AOI, reader(red=1000, nir=4000, scl=4))
    assert r["NDVI"].shape == (GRID, GRID) and abs(float(r["NDVI"][0, 0]) - 0.6) < 1e-3 and not r["CLOUD"].any()
    c = rasters.read_s2(s2_item("b"), AOI, reader(scl=9))
    assert c["CLOUD"].all()


def test_s2_offset_from_stac_metadata_and_bad_scaling_refused():
    ok = rasters.read_s2(s2_item("c", extra={"raster:bands": [{"offset": -0.1}]}), AOI, reader(red=1200, nir=4200))
    assert abs(float(ok["NDVI"][0, 0]) - (0.32 - 0.02) / (0.32 + 0.02)) < 1e-3
    with pytest.raises(ValueError):   # offset larger than the signal => negative reflectance => refuse, never fake NDVI
        rasters.read_s2(s2_item("d", extra={"raster:bands": [{"offset": -0.5}]}), AOI, reader(red=1200, nir=4200))


def test_cache_means_second_read_does_not_touch_the_network():
    rasters.read_s2(s2_item("e"), AOI, reader())
    def boom(*a, **k):
        raise AssertionError("network used")
    assert rasters.read_s2(s2_item("e"), AOI, boom)["NDVI"].shape == (GRID, GRID)


def test_missing_asset_is_a_clear_error():
    with pytest.raises(NotConfigured, match="nir"):
        rasters.read_s2(s2_item("f", assets=("red", "scl")), AOI, reader())


def test_s1_db_conversion_and_partial_coverage_refused():
    it = {"id": "s1a", "collection": "sentinel-1-rtc", "properties": {"datetime": "2023-06-15T00:00:00Z"},
          "assets": {"vv": {"href": "https://x/vv.tif"}, "vh": {"href": "https://x/vh.tif"}}}
    full = lambda h, b, categorical=False, shape=None: np.full((GRID, GRID), 0.1 if "vv" in h else 0.01, "float32")  # noqa: E731
    r = rasters.read_s1(it, AOI, full)
    assert abs(float(r["VV"][0, 0]) + 10) < 0.01 and abs(float(r["VH"][0, 0]) + 20) < 0.01
    it["id"] = "s1b"
    empty = lambda h, b, categorical=False, shape=None: np.zeros((GRID, GRID), "float32")  # noqa: E731
    with pytest.raises(NotConfigured):
        rasters.read_s1(it, AOI, empty)


def test_one_orbit_filter_keeps_majority_geometry():
    f = lambda o, r: {"properties": {"sat:orbit_state": o, "sat:relative_orbit": r}}  # noqa: E731
    out = _one_orbit([f("descending", 1), f("descending", 1), f("ascending", 2)])
    assert len(out) == 2 and all(x["properties"]["sat:orbit_state"] == "descending" for x in out)


def test_pc_signing_only_for_azure_blobs(monkeypatch):
    assert rasters.sign_href("https://sentinel-cogs.s3.us-west-2.amazonaws.com/x.tif", "c") .endswith("x.tif")
    calls = []
    class R:
        def raise_for_status(self): ...
        def json(self): return {"token": "sv=1&sig=abc"}
    monkeypatch.setattr(rasters.httpx, "get", lambda *a, **k: calls.append(a) or R())
    rasters._sas.clear()
    assert rasters.sign_href("https://pc.blob.core.windows.net/a/b.tif", "sentinel-1-rtc").endswith("?sv=1&sig=abc")
    rasters.sign_href("https://pc.blob.core.windows.net/a/c.tif", "sentinel-1-rtc")
    assert len(calls) == 1   # token cached


def test_total_failure_is_an_error_not_silence():
    ad = Sentinel2Adapter(mode="stac")
    with pytest.raises(NotConfigured, match="could be read"):
        fetch_assets(ad, [s2_item("z1"), s2_item("z2")], AOI)   # real reader -> unreachable host -> all fail


def test_synthetic_imagery_refused_outside_demo(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(type(s), "synthetic_allowed", property(lambda self: False))
    for ad in (Sentinel2Adapter(mode="offline"), Sentinel1Adapter(mode="offline")):
        with pytest.raises(NotConfigured):
            ad.search(AOI, date(2023, 1, 1), date(2023, 2, 1), plot_key="k")


def test_forest_gate_masks_non_forest_pixels():
    from app.adapters.cutoff import HansenAdapter
    def rd(layer, tile, bounds, shape=None):
        n = shape or (40, 40)
        arr = np.zeros(n, "uint8")
        if layer == "treecover2000":
            arr[:] = 90
        else:
            arr[:, : n[1] // 2] = 12     # western half cleared in 2012 => not forest at cut-off
        return arr, None
    m = HansenAdapter(reader=rd).forest_mask(AOI, GRID)
    assert m.shape == (GRID, GRID) and not m[:, :GRID // 2 - 2].any() and m[:, GRID // 2 + 2:].all()


def test_earth_search_offset_flag_wins_over_legacy_raster_bands():
    it = s2_item("g", extra={"raster:bands": [{"offset": -0.1}]})
    it["properties"]["earthsearch:boa_offset_applied"] = True
    r = rasters.read_s2(it, AOI, reader(red=1000, nir=4000))   # values already shifted: NDVI must be 0.6, not saturated
    assert abs(float(r["NDVI"][0, 0]) - 0.6) < 1e-3


def test_saturated_ndvi_is_refused():
    with pytest.raises(ValueError, match="saturated"):
        rasters.read_s2(s2_item("h", extra={"raster:bands": [{"offset": -0.1}]}), AOI, reader(red=1010, nir=4000))


def test_duplicate_reprocessed_scenes_do_not_fake_persistence():
    from datetime import datetime

    from app.adapters.base import Asset
    from app.analytics.monitoring import detect_optical, plot_pixel_mask
    pm = plot_pixel_mask(AOI)
    def asset(i, d, v):
        return Asset(i, "optical", datetime.fromisoformat(d), {"NDVI": np.full((GRID, GRID), v, "float32"),
                                                             "CLOUD": np.zeros((GRID, GRID), bool)})
    base = [asset(f"b{k}", f"2020-06-{k:02d}T14:00:00", 0.85) for k in (1, 6, 11, 16)]
    params = {"min_clearing_ha": 0.01, "ndvi_drop_threshold": 0.25}
    one_obs = base + [asset("a_0", "2021-06-05T14:00:00", 0.3), asset("a_1", "2021-06-05T14:00:00", 0.3)]
    det, hits = detect_optical(one_obs, AOI, date(2021, 1, 1), params)
    assert pm.any() and det.alert_type is None and not hits          # same pass twice is ONE observation
    two_obs = one_obs + [asset("c_0", "2021-06-10T14:00:00", 0.3)]
    det, hits = detect_optical(two_obs, AOI, date(2021, 1, 1), params)
    assert det.alert_type == "clearing_optical" and det.scene_ids


def test_transient_haze_streak_does_not_create_or_keep_an_alert():
    from datetime import datetime, timedelta

    from app.adapters.base import Asset
    from app.analytics.monitoring import detect_optical
    def asset(k, d, v):
        return Asset(f"s{k}", "optical", datetime(2021, 6, 1) + timedelta(days=d),
                     {"NDVI": np.full((GRID, GRID), v, "float32"), "CLOUD": np.zeros((GRID, GRID), bool)})
    base = [Asset(f"b{k}", "optical", datetime(2020, 6, k), {"NDVI": np.full((GRID, GRID), 0.85, "float32"),
                                                             "CLOUD": np.zeros((GRID, GRID), bool)}) for k in (1, 6, 11, 16)]
    params = {"min_clearing_ha": 0.01, "ndvi_drop_threshold": 0.25}
    # two hazy dates then six clear forest dates: must be no alert (the old logic kept it forever)
    series = [0.3, 0.3] + [0.85] * 6
    det, _ = detect_optical(base + [asset(i, 5 * i, v) for i, v in enumerate(series)], AOI, date(2021, 1, 1), params)
    assert det.alert_type is None
    # genuine clearing: forest first, then sustained drop => alert with onset at the first dropped date
    series = [0.85] * 3 + [0.3] * 6
    det, _ = detect_optical(base + [asset(i, 5 * i, v) for i, v in enumerate(series)], AOI, date(2021, 1, 1), params)
    assert det.alert_type == "clearing_optical" and det.first_seen == date(2021, 6, 16)


def test_high_scene_cloud_cover_scenes_are_ignored():
    from datetime import datetime

    from app.adapters.base import Asset
    from app.analytics.monitoring import detect_optical
    ok = np.zeros((GRID, GRID), bool)
    base = [Asset(f"b{k}", "optical", datetime(2020, 6, k), {"NDVI": np.full((GRID, GRID), 0.85, "float32"), "CLOUD": ok}) for k in (1, 6, 11)]
    hazy = [Asset(f"h{k}", "optical", datetime(2021, 6, k), {"NDVI": np.full((GRID, GRID), 0.2, "float32"), "CLOUD": ok},
                  {"scene_cloud_cover": 70.0}) for k in (1, 6, 11)]
    det, _ = detect_optical(base + hazy, AOI, date(2021, 1, 1), {"min_clearing_ha": 0.01, "ndvi_drop_threshold": 0.25})
    assert det.alert_type is None and det.s2_clear_obs == 0
