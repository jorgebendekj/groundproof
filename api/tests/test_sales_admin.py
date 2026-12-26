import pytest
from conftest import login

from app import pricing


def test_pricing_ladder():
    assert pricing.pilot_price(10)[0] == 2500 and pricing.pilot_price(50)[0] == 2500
    assert pricing.pilot_price(100)[0] == 6000
    assert pricing.pilot_price(75)[0] == 4250
    over = pricing.pilot_price(120)
    assert over[0] == 7000 and "custom" in over[1]
    q = pricing.quote(60, field_plots=10, sar_cases=2)
    assert q["total_eur"] == 3200 + 900 + 800 and q["deposit_pct"] == 40
    assert round(q["deposit_eur"], 2) == round(q["total_eur"] * 0.4, 2)


def test_seed_is_idempotent_and_staff_only(client, admin, analyst, buyer):
    assert client.post("/api/prospects/seed", headers=analyst).status_code == 403
    assert client.get("/api/prospects", headers=buyer).status_code == 403
    a = client.post("/api/prospects/seed", headers=admin).json()
    assert a["added"] == a["total"] >= 50
    assert client.post("/api/prospects/seed", headers=admin).json()["added"] == 0
    rows = client.get("/api/prospects?tier=1&q=de heus", headers=analyst).json()
    assert rows and rows[0]["company"] == "De Heus Polska" and rows[0]["country"] == "PL"
    unv = [p for p in client.get("/api/prospects", headers=admin).json() if not p["verified"]]
    assert unv and all("UNVERIFIED" in (p["notes"] or "") for p in unv)
    # personal contact data is not seeded
    assert all(p["contacts"] == [] for p in client.get("/api/prospects", headers=admin).json() if p["source"] == "research")


def test_prospect_lifecycle_workspace_pilot_and_proposal(client, admin, analyst):
    p = client.post("/api/prospects", headers=analyst, json={"company": "Lifecycle Feed SA", "country": "PL"}).json()
    assert client.patch(f"/api/prospects/{p['id']}", headers=analyst, json={"status": "nope"}).status_code == 422
    p = client.patch(f"/api/prospects/{p['id']}", headers=analyst,
                     json={"status": "call_booked", "next_step": "Call Monday", "next_step_at": "2027-01-04"}).json()
    assert p["status"] == "call_booked" and p["next_step_at"].startswith("2027-01-04")
    client.post(f"/api/prospects/{p['id']}/activity", headers=analyst, json={"text": "Sent email A"})
    assert any("Sent email A" in a["text"] for a in client.get("/api/prospects?q=lifecycle", headers=admin).json()[0]["activity"])
    # no workspace yet -> cannot create a pilot
    assert client.post("/api/pilots", headers=analyst, json={"prospect_id": p["id"], "plots": 60}).status_code == 422
    assert client.post(f"/api/prospects/{p['id']}/workspace", headers=analyst, json={}).status_code == 403
    ws = client.post(f"/api/prospects/{p['id']}/workspace", headers=admin, json={"buyer_email": "Buyer@Lifecycle.example"}).json()
    assert ws["buyer_email"] == "buyer@lifecycle.example" and ws["temp_password"]
    # first login forces a password change, then works with the new one
    h = login(client, ws["buyer_email"], ws["temp_password"])
    assert client.get("/api/auth/me", headers=h).json()["must_change_password"] is True
    bad = client.post("/api/auth/change-password", headers=h, json={"current_password": "wrong", "new_password": "A-long-new-pass1"})
    assert bad.status_code == 403
    short = client.post("/api/auth/change-password", headers=h, json={"current_password": ws["temp_password"], "new_password": "short"})
    assert short.status_code == 422
    assert client.post("/api/auth/change-password", headers=h, json={"current_password": ws["temp_password"], "new_password": "A-long-new-pass1"}).status_code == 200
    h2 = login(client, ws["buyer_email"], "A-long-new-pass1")
    assert client.get("/api/auth/me", headers=h2).json()["must_change_password"] is False
    # pilot + proposal + deposit
    pilot = client.post("/api/pilots", headers=analyst, json={"prospect_id": p["id"], "plots": 80, "field_plots": 5}).json()
    assert pilot["price_eur"] == 2500 + 30 * 70 + 450 and pilot["status"] == "proposed"
    pdf = client.get(f"/api/pilots/{pilot['id']}/proposal.pdf", headers=analyst)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert client.patch(f"/api/pilots/{pilot['id']}", headers=analyst, json={"deposit_paid": True}).status_code == 403
    done = client.patch(f"/api/pilots/{pilot['id']}", headers=admin, json={"deposit_paid": True}).json()
    assert done["status"] == "deposit_paid" and done["deposit_paid_at"]
    assert client.get("/api/prospects?q=lifecycle", headers=admin).json()[0]["status"] == "pilot_won"
    f = client.get("/api/prospects/funnel", headers=admin).json()
    assert f["pilots"]["booked_eur"] >= pilot["price_eur"] and f["pilots"]["deposits_paid"] >= 1
    # the client sees usage for their own org only
    u = client.get("/api/usage", headers=h2).json()
    assert u["organization_id"] == ws["organization_id"] and u["plots"] == 0
    csv = client.get("/api/prospects/export.csv", headers=admin)
    assert csv.status_code == 200 and "Lifecycle Feed SA" in csv.text


def test_outreach_templates_keep_legal_wording(client, analyst, buyer):
    assert client.get("/api/outreach/templates", headers=buyer).status_code == 403
    t = client.get("/api/outreach/templates", headers=analyst).json()
    assert t["templates"] and t["call_script"] and "at least 4%" in t["legal_wording"]
    for tpl in t["templates"]:
        assert "\u2014" not in tpl["body"] and "\u2014" not in tpl["subject"]      # no em dashes
        low = tpl["body"].lower()
        assert not any(w in low for w in ("we certify", "guarantee compliance", "fully compliant", "100% compliant"))


def test_user_admin(client, admin, analyst):
    assert client.get("/api/admin/users", headers=analyst).status_code == 403
    org = client.post("/api/admin/organizations", headers=admin, json={"name": "Admin Test Org"}).json()["id"]
    assert client.post("/api/admin/organizations", headers=admin, json={"name": "Admin Test Org"}).status_code == 409
    assert client.post("/api/admin/users", headers=admin, json={"email": "x@y.z", "role": "king"}).status_code == 422
    assert client.post("/api/admin/users", headers=admin, json={"email": "x@y.z", "role": "buyer"}).status_code == 422
    u = client.post("/api/admin/users", headers=admin, json={"email": "new@client.example", "role": "buyer",
                                                              "organization_id": org}).json()
    assert u["temp_password"] and u["emailed"] is False and "new@client.example" in u["invite_text"]
    assert client.post("/api/admin/users", headers=admin, json={"email": "NEW@client.example", "role": "buyer",
                                                                  "organization_id": org}).status_code == 409
    h = login(client, "new@client.example", u["temp_password"])
    # reset password invalidates the old one
    r = client.post(f"/api/admin/users/{u['id']}/reset-password", headers=admin).json()
    assert client.post("/api/auth/login", json={"email": "new@client.example", "password": u["temp_password"]}).status_code == 401
    login(client, "new@client.example", r["temp_password"])
    # deactivate: login and existing tokens both stop working
    assert client.patch(f"/api/admin/users/{u['id']}", headers=admin, json={"active": False}).json()["active"] is False
    assert client.post("/api/auth/login", json={"email": "new@client.example", "password": r["temp_password"]}).status_code == 401
    assert client.get("/api/auth/me", headers=h).status_code == 401
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.patch(f"/api/admin/users/{me['id']}", headers=admin, json={"active": False}).status_code == 409
    assert client.patch(f"/api/admin/users/{me['id']}", headers=admin, json={"role": "buyer"}).status_code == 409


def test_login_throttle(client):
    body = {"email": "throttle@example.com", "password": "nope"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(10)]
    assert codes[:8] == [401] * 8 and codes[8:] == [429, 429]
    # other accounts are unaffected
    assert client.post("/api/auth/login", json={"email": "admin@example.com", "password": "change-me-admin"}).status_code == 200


@pytest.mark.parametrize("path", ["/api/preaudits", "/api/prospects", "/api/pilots", "/api/admin/users", "/api/usage"])
def test_requires_auth(client, path):
    assert client.get(path).status_code == 401
