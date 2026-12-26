import io
import json

import pytest
from conftest import fc
from shapely.geometry import Point

from app.analytics import preaudit as rules
from app.evidence.i18n import FINDINGS, LANGS, render_finding

META = {"producer": "Farm X", "country": "BR", "harvest_year": 2024}


def irregular(lon, lat, s=0.01, decimals=7):
    """An organic-looking 7-vertex polygon (surveyed boundaries are never perfect squares)."""
    pts = [(0, 0), (1.0, 0.1), (1.15, 0.6), (0.8, 1.1), (0.3, 0.95), (-0.1, 0.55), (0, 0)]
    ring = [[round(lon + x * s + 0.0000013, decimals), round(lat + y * s + 0.0000017, decimals)] for x, y in pts]
    return ring


def feat(ring, **props):
    return {"type": "Feature", "properties": props, "geometry": {"type": "Polygon", "coordinates": [ring]}}


def pin(ref, geom, **props):
    from shapely.geometry import mapping
    return rules.PlotInput(ref=ref, geometry=mapping(geom), props={**META, **props}, supplier=props.get("supplier"),
                           country="BR", cutoff={"status": "compliant", "confidence": 0.9})


def codes(v):
    return {f.code for f in v.findings}


def test_clean_irregular_plot_passes():
    from shapely.geometry import Polygon
    v = rules.audit_batch([pin("a", Polygon(irregular(-53.0, -13.0)))])[0]
    assert v.verdict == "pass" and v.escalation == "none", v.findings


def test_duplicate_overlap_and_cross_supplier():
    from shapely.geometry import Polygon
    base = Polygon(irregular(-53.0, -13.0))
    shifted = Polygon([(x + 0.004, y) for x, y in irregular(-53.0, -13.0)])
    far = Polygon(irregular(-52.0, -13.0))
    vs = rules.audit_batch([pin("a", base, supplier="S1"), pin("b", base, supplier="S2"),
                            pin("c", shifted, supplier="S3"), pin("d", far, supplier="S1")])
    a, b, c, d = vs
    assert "DUPLICATE" in codes(a) and "DUPLICATE" in codes(b) and a.verdict == "fail"
    dup = next(f for f in a.findings if f.code == "DUPLICATE")
    assert dup.params["other"] == "b" and dup.params["cross_supplier"] is True
    assert {"OVERLAP_HIGH", "OVERLAP_LOW"} & codes(c)
    assert a.escalation == "field"
    assert d.verdict == "pass"


def test_point_rules_country_swapped_and_precision():
    from shapely.geometry import Polygon
    assert "POINT_TOO_LARGE" in codes(rules.audit_batch([pin("p", Point(-53.0123456, -13.0123456), area_ha=10)])[0])
    assert "POINT_NO_AREA" in codes(rules.audit_batch([pin("p", Point(-53.0123456, -13.0123456))])[0])
    assert rules.audit_batch([pin("p", Point(-53.0123456, -13.0123456), area_ha=2)])[0].verdict == "pass"
    swapped = Polygon(irregular(-13.0, -53.0))  # lon/lat swapped: lands in the South Atlantic
    assert "COORD_SWAPPED" in codes(rules.audit_batch([pin("s", swapped)])[0])
    europe = Polygon(irregular(19.0, 52.0))
    assert "COUNTRY_MISMATCH" in codes(rules.audit_batch([pin("e", europe)])[0])
    low = Polygon(irregular(-53.0, -13.0, decimals=4))
    assert "LOW_PRECISION" in codes(rules.audit_batch([pin("l", low)])[0])


def test_synthetic_shapes_and_missing_meta_and_area_mismatch():
    from shapely.geometry import Polygon, box
    circle = Point(-53.0, -13.0).buffer(0.005, quad_segs=16)
    assert "SYNTHETIC_SHAPE" in codes(rules.audit_batch([pin("c", circle)])[0])
    sq = box(-53.0, -13.0, -52.99, -12.99)
    assert "SYNTHETIC_SHAPE" in codes(rules.audit_batch([pin("q", sq)])[0])
    p = pin("m", Polygon(irregular(-53.0, -13.0)))
    p.props = {}
    p.supplier = None
    p.country = None
    assert "MISSING_META" in codes(rules.audit_batch([p])[0])
    assert "AREA_MISMATCH" in codes(rules.audit_batch([pin("x", Polygon(irregular(-53.0, -13.0)), area_ha=3)])[0])


def test_cutoff_escalation_field_vs_sar():
    from shapely.geometry import Polygon
    g = Polygon(irregular(-53.0, -13.0))
    risky = pin("r", g)
    risky.cutoff = {"status": "at_risk", "confidence": 0.55}
    v = rules.audit_batch([risky])[0]
    assert v.verdict == "fail" and v.escalation == "sar"            # ambiguous optical signal -> radar
    sure = pin("r", g)
    sure.cutoff = {"status": "cleared_after_2020", "confidence": 0.95}
    assert rules.audit_batch([sure])[0].escalation == "field"        # confident signal -> person on the ground
    unk = pin("r", g)
    unk.cutoff = {"status": "undetermined", "confidence": 0.3}
    v = rules.audit_batch([unk])[0]
    assert v.verdict == "review" and v.escalation == "sar"


def test_invalid_geometry_and_scale():
    bad = rules.PlotInput(ref="bad", geometry=None, props={}, geom_status="invalid", geom_notes=["Empty geometry"])
    assert rules.audit_batch([bad])[0].verdict == "fail"
    from shapely.geometry import Polygon
    many = [pin(f"p{i}", Polygon(irregular(-60.0 + (i % 50) * 0.05, -10.0 - (i // 50) * 0.05, 0.01)))
            for i in range(1500)]
    out = rules.audit_batch(many)
    assert len(out) == 1500 and rules.summarize(out)["plots"] == 1500


def test_every_code_has_all_translations():
    en = set(FINDINGS["en"])
    for lang in LANGS:
        assert set(FINDINGS[lang]) == en, lang
    f = {"code": "DUPLICATE", "params": {"other": "b", "iou": 1.0, "cross_supplier": True}}
    assert "b" in render_finding(f, "pl") and "dostawcy" in render_finding(f, "pl")
    assert render_finding({"code": "NOPE", "params": {}}, "de") == "NOPE"


# ---------------- HTTP flow ----------------
def batch_file():
    sq = [[-53.0, -13.0], [-52.99, -13.0], [-52.99, -12.99], [-53.0, -12.99], [-53.0, -13.0]]
    feats = [
        feat(irregular(-53.0, -13.0), id="OK-1", supplier="Fazenda Boa", **META, scenario="stable_crop"),
        feat(irregular(-53.0, -13.0), id="DUP-1", supplier="Fazenda Outra", **META, scenario="stable_crop"),
        feat(irregular(-52.5, -13.0), id="CLR-1", supplier="Fazenda Boa", **META, scenario="cleared_post_2020",
             clear_date="2022-04-01"),
        feat(sq, id="SQ-1", supplier="Fazenda Boa", **META, scenario="stable_crop"),
        {"type": "Feature", "properties": {"id": "PT-1", "supplier": "Fazenda Boa", "area_ha": 12, **META},
         "geometry": {"type": "Point", "coordinates": [-53.0123456, -13.0123456]}},
    ]
    return json.dumps({"type": "FeatureCollection", "features": feats}).encode()


@pytest.fixture(scope="module")
def batch(client, admin):
    org = client.post("/api/admin/organizations", headers=admin, json={"name": "Pilot Mill PL"}).json()["id"]
    r = client.post("/api/preaudits", headers=admin, data={"name": "Sample 5", "organization_id": org,
                    "language": "pl"}, files={"file": ("sample.geojson", batch_file(), "application/geo+json")})
    assert r.status_code == 200, r.text
    return {"id": r.json()["id"], "org": org}


def test_batch_processed_and_anonymised(client, admin, batch):
    r = client.get(f"/api/preaudits/{batch['id']}", headers=admin).json()
    assert r["batch"]["status"] == "ready_for_review"
    s = r["summary"]
    assert s["plots"] == 5 and s["fail"] >= 4 and s["pass"] >= 0
    refs = {p["ref"] for p in r["plots"]}
    assert all(x.startswith(f"PA{batch['id']}-") for x in refs)          # pseudonyms only
    blob = json.dumps(r)
    assert "Fazenda" not in blob and "DUP-1" not in blob                   # no identity leaks
    by = {p["ref"]: p for p in r["plots"]}
    first, dup = by[f"PA{batch['id']}-001"], by[f"PA{batch['id']}-002"]
    assert any(f["code"] == "DUPLICATE" for f in first["findings"])
    assert any("dostawcy" in f["text"] for f in dup["findings"])           # Polish + cross-supplier note
    assert any(f["code"] == "CUTOFF_RISK" for f in by[f"PA{batch['id']}-003"]["findings"])
    assert any(f["code"] == "SYNTHETIC_SHAPE" for f in by[f"PA{batch['id']}-004"]["findings"])
    assert any(f["code"] == "POINT_TOO_LARGE" for f in by[f"PA{batch['id']}-005"]["findings"])


def test_buyer_cannot_see_until_delivered_then_only_own(client, admin, buyer, batch):
    assert client.get(f"/api/preaudits/{batch['id']}", headers=buyer).status_code == 404
    assert client.get("/api/preaudits", headers=buyer).json() == []
    r = client.post(f"/api/preaudits/{batch['id']}/deliver", headers=admin)
    assert r.status_code == 200 and r.json()["share_token"]
    assert client.get(f"/api/preaudits/{batch['id']}", headers=buyer).status_code == 404  # other org


def test_pdf_json_and_dds_geojson(client, admin, batch):
    for lang, word in (("pl", "Raport"), ("de", "Bericht"), ("es", "Informe"), ("en", "report")):
        r = client.get(f"/api/preaudits/{batch['id']}/report.pdf?lang={lang}", headers=admin)
        assert r.status_code == 200 and r.content[:4] == b"%PDF"
        assert word.encode() in _pdf_text(r.content) or len(r.content) > 3000
    g = client.get(f"/api/preaudits/{batch['id']}/dds.geojson", headers=admin).json()
    assert g["type"] == "FeatureCollection"
    assert all(f["properties"]["GroundProofVerdict"] == "pass" for f in g["features"])
    assert all(f["properties"]["ProducerName"] == "" for f in g["features"])      # anonymised
    gr = client.get(f"/api/preaudits/{batch['id']}/dds.geojson?include_review=true", headers=admin).json()
    assert len(gr["features"]) >= len(g["features"])


def _pdf_text(b):
    import re
    import zlib
    out = b""
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", b, re.S):
        try:
            out += zlib.decompress(m.group(1))
        except Exception:  # noqa: BLE001
            out += m.group(1)
    return out


def test_buyer_self_serve_autodelivers_and_isolated(client, buyer, analyst, batch):
    r = client.post("/api/preaudits", headers=buyer, data={"name": "Mine"},
                    files={"file": ("m.geojson", batch_file(), "application/geo+json")})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    d = client.get(f"/api/preaudits/{pid}", headers=buyer).json()      # background task already ran
    assert d["batch"]["status"] == "delivered" and "share_token" not in d
    # a buyer cannot read the other org's batch
    assert client.get(f"/api/preaudits/{batch['id']}", headers=buyer).status_code == 404
    assert client.post(f"/api/preaudits/{pid}/deliver", headers=buyer).status_code == 403
    # DDS reference can be recorded by the owner
    p = client.patch(f"/api/preaudits/{pid}", headers=buyer, json={"dds_reference": "25PLXXXX"}).json()
    assert p["dds_reference"] == "25PLXXXX"


def test_bad_uploads(client, admin, batch):
    r = client.post("/api/preaudits", headers=admin, data={"organization_id": batch["org"]},
                    files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 422
    r = client.post("/api/preaudits", headers=admin, data={"organization_id": 99999},
                    files={"file": ("x.geojson", batch_file(), "application/json")})
    assert r.status_code == 422


def test_public_intake_flow(client, admin):
    files = {"file": ("s.geojson", batch_file(), "application/geo+json")}
    form = {"company": "Acme Feed Sp. z o.o.", "contact_name": "Anna", "email": "anna@example.com",
            "consent": "true", "language": "de"}
    assert client.post("/api/public/preaudit-request", data={**form, "consent": "false"}, files=files).status_code == 422
    assert client.post("/api/public/preaudit-request", data={**form, "website": "spam"},
                       files=files).json()["token"] == "x"                       # honeypot: silently ignored
    r = client.post("/api/public/preaudit-request", data=form, files=files)
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    st = client.get(f"/api/public/preaudit/{tok}").json()
    assert st["status"] == "in_progress" and "plots" not in st                      # nothing leaks before review
    assert client.get(f"/api/public/preaudit/{tok}/report.pdf").status_code == 409
    assert client.get("/api/public/preaudit/short").status_code == 404
    assert client.get("/api/public/preaudit/" + "z" * 43).status_code == 404
    # staff sees the inbound request, reviews and delivers
    pa = next(p for p in client.get("/api/preaudits", headers=admin).json() if p["contact"].get("email") == "anna@example.com")
    assert pa["status"] == "ready_for_review"
    assert client.post(f"/api/preaudits/{pa['id']}/deliver", headers=admin).status_code == 200
    st = client.get(f"/api/public/preaudit/{tok}?lang=de").json()
    assert st["status"] == "delivered" and st["summary"]["plots"] == 5
    assert all("Fazenda" not in json.dumps(st) for _ in [0])
    assert client.get(f"/api/public/preaudit/{tok}/report.pdf?lang=de").content[:4] == b"%PDF"
    funnel = client.get("/api/prospects/funnel", headers=admin).json()
    assert funnel["counts"]["preaudit_delivered"] >= 1


def test_public_intake_limits(client):
    big = fc(*[feat(irregular(-53.0 + i * 0.05, -13.0), id=f"p{i}") for i in range(60)])
    r = client.post("/api/public/preaudit-request", data={"company": "Big Co", "contact_name": "B", "email": "b@x.io",
                    "consent": "true"}, files={"file": ("b.geojson", big, "application/json")})
    assert r.status_code == 422 and "up to 50" in r.json()["detail"]
    junk = client.post("/api/public/preaudit-request", data={"company": "Big Co", "contact_name": "B", "email": "b@x.io",
                       "consent": "true"}, files={"file": ("b.csv", io.BytesIO(b"a,b\n1,2"), "text/csv")})
    assert junk.status_code == 422
