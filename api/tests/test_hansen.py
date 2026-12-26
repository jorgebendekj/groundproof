"""Hansen adapter logic with an injected raster reader (no network)."""
import numpy as np
import pytest
from affine import Affine
from shapely.geometry import box, mapping

from app.adapters.base import NotConfigured
from app.adapters.cutoff import HansenAdapter, get_cutoff_adapter, hansen_tiles
from app.config import get_settings

PLOT = box(-55.0010, -12.0010, -55.0000, -12.0000)  # ~40x40 px at 0.00025 deg


def reader_for(loss, tree):
    def _r(layer, tile, bounds, shape=None):
        n = 40
        arr = {"lossyear": loss, "treecover2000": tree}[layer]
        tr = Affine(0.00025, 0, -55.0010, 0, -0.00025, -12.0000)
        return np.full((n, n), arr, dtype="uint8") if np.isscalar(arr) else arr, tr
    return _r


def test_tiles_and_names():
    assert hansen_tiles(-55.7, -10.01, -55.69, -9.99) == [(0, -60), (-10, -60)]
    assert hansen_tiles(-55.7, -12.5, -55.69, -12.49) == [(-10, -60)]


def test_loss_after_cutoff_is_at_risk():
    loss = np.zeros((40, 40), dtype="uint8"); loss[:10, :10] = 22   # 100 px of loss in 2022
    a = HansenAdapter(reader=reader_for(loss, 80))
    r = a.check("k", mapping(PLOT), {})
    assert r.status == "at_risk" and r.columns["loss_2021_on_ha"] > 0.5
    assert "Tree-cover loss" in r.notes[-1]


def test_loss_before_cutoff_is_not_flagged():
    r = HansenAdapter(reader=reader_for(15, 80)).check("k", mapping(PLOT), {})   # loss in 2015 only
    assert r.status == "compliant" and r.columns["loss_2001_2020_ha"] > 0 and r.columns["loss_2021_on_ha"] == 0


def test_no_forest_baseline_is_compliant_with_note():
    r = HansenAdapter(reader=reader_for(0, 0)).check("k", mapping(PLOT), {})
    assert r.status == "compliant" and any("Little tree cover" in n for n in r.notes)


def test_read_failure_is_undetermined_not_compliant():
    def boom(*a):
        raise OSError("network down")
    r = HansenAdapter(reader=boom).check("k", mapping(PLOT), {})
    assert r.status == "undetermined" and r.confidence == 0.0


def test_attribution_and_version_recorded():
    r = HansenAdapter(reader=reader_for(0, 80)).check("k", mapping(PLOT), {})
    assert "CC BY 4.0" in r.columns["attribution"] and r.columns["data_source"].startswith("Hansen GFC")


def test_mock_refused_outside_demo_mode(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(type(s), "synthetic_allowed", property(lambda self: False))
    with pytest.raises(NotConfigured):
        get_cutoff_adapter("mock")
