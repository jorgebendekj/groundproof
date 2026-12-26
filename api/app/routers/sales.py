"""Sales pipeline (prospects), pilots, pricing, usage and outreach templates. Staff only, except usage for buyers."""
from __future__ import annotations

import csv
import io
import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import pricing
from ..config import get_settings
from ..db import get_db
from ..evidence.proposal import proposal_pdf
from ..models import (
    PILOT_STATUSES,
    PROSPECT_STATUSES,
    Alert,
    FieldCapture,
    Organization,
    Pilot,
    Plot,
    PreAudit,
    Prospect,
    User,
    now,
)
from ..security import audit, current_user, hash_password, require
from .common import STAFF

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
STAFF_ONLY = require(*STAFF)
DATA = Path(__file__).resolve().parents[1] / "data"


def prospect_out(p: Prospect) -> dict[str, Any]:
    return {"id": p.id, "company": p.company, "tier": p.tier, "track": p.track, "country": p.country, "hub": p.hub,
            "segment": p.segment, "persona": p.persona, "angle": p.angle, "status": p.status,
            "next_step": p.next_step, "next_step_at": p.next_step_at.isoformat() if p.next_step_at else None,
            "notes": p.notes, "contacts": p.contacts or [], "activity": (p.activity or [])[-30:], "verified": p.verified,
            "source": p.source, "organization_id": p.organization_id, "owner_id": p.owner_id,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None}


class ProspectIn(BaseModel):
    company: str = Field(min_length=2, max_length=200)
    tier: str = "1"
    track: str = "primary_operator"
    country: str | None = Field(default=None, max_length=2)
    hub: str | None = None
    segment: str | None = None
    persona: str | None = None
    angle: str | None = None
    notes: str | None = None
    contacts: list[dict[str, str]] = []


class ProspectPatch(BaseModel):
    status: str | None = None
    next_step: str | None = None
    next_step_at: str | None = None
    notes: str | None = None
    persona: str | None = None
    angle: str | None = None
    contacts: list[dict[str, str]] | None = None
    owner_id: int | None = None


def _log(p: Prospect, user: User, text: str) -> None:
    p.activity = [*(p.activity or []), {"at": now().isoformat(), "by": user.email, "text": text}]


@router.get("/prospects")
def list_prospects(db: DB, user: Annotated[User, Depends(STAFF_ONLY)], status: str | None = None,
                   tier: str | None = None, q: str | None = None):
    qs = select(Prospect).order_by(Prospect.tier, Prospect.company)
    if status:
        qs = qs.where(Prospect.status == status)
    if tier:
        qs = qs.where(Prospect.tier == tier)
    out = [prospect_out(p) for p in db.scalars(qs).all()]
    if q:
        out = [o for o in out if q.lower() in (o["company"] + " " + (o["segment"] or "")).lower()]
    return out


@router.post("/prospects")
def add_prospect(body: ProspectIn, db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    p = Prospect(**body.model_dump(), source="manual", owner_id=user.id)
    _log(p, user, "created")
    db.add(p)
    db.flush()
    audit(db, user, "prospect_create", "prospect", p.id, None, {"company": p.company})
    db.commit()
    return prospect_out(p)


@router.patch("/prospects/{pid}")
def patch_prospect(pid: int, body: ProspectPatch, db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    p = db.get(Prospect, pid)
    if not p:
        raise HTTPException(404, "Prospect not found")
    before = {"status": p.status, "next_step": p.next_step}
    if body.status is not None:
        if body.status not in PROSPECT_STATUSES:
            raise HTTPException(422, f"status must be one of {PROSPECT_STATUSES}")
        if body.status != p.status:
            _log(p, user, f"status: {p.status} -> {body.status}")
        p.status = body.status
    for k in ("next_step", "notes", "persona", "angle", "contacts", "owner_id"):
        v = getattr(body, k)
        if v is not None:
            setattr(p, k, v)
    if body.next_step_at is not None:
        try:
            p.next_step_at = datetime.fromisoformat(body.next_step_at) if body.next_step_at else None
        except ValueError as e:
            raise HTTPException(422, "next_step_at must be an ISO date") from e
    audit(db, user, "prospect_update", "prospect", p.id, before, {"status": p.status, "next_step": p.next_step})
    db.commit()
    return prospect_out(p)


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/prospects/{pid}/activity")
def add_activity(pid: int, body: NoteIn, db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    p = db.get(Prospect, pid)
    if not p:
        raise HTTPException(404, "Prospect not found")
    _log(p, user, body.text)
    audit(db, user, "prospect_note", "prospect", p.id)
    db.commit()
    return prospect_out(p)


@router.post("/prospects/seed")
def seed_prospects(db: DB, user: Annotated[User, Depends(require("admin"))]):
    """Idempotent: loads the research-pack target map (company level only; no personal contact data)."""
    rows = json.loads((DATA / "prospects_seed.json").read_text("utf-8"))
    have = {(p.company, p.tier) for p in db.scalars(select(Prospect)).all()}
    added = 0
    for r in rows:
        if (r["company"], r["tier"]) in have:
            continue
        p = Prospect(**r, source="research", owner_id=user.id)
        if not r.get("verified", True):
            p.notes = ((p.notes or "") + " [UNVERIFIED in source research]").strip()
        _log(p, user, "seeded from research pack")
        db.add(p)
        added += 1
    audit(db, user, "prospects_seed", "prospect", "bulk", None, {"added": added})
    db.commit()
    return {"added": added, "total": len(rows)}


@router.get("/prospects/funnel")
def funnel(db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    counts = dict.fromkeys(PROSPECT_STATUSES, 0)
    for st, n in db.execute(select(Prospect.status, func.count()).group_by(Prospect.status)).all():
        counts[st] = n
    pre = db.scalars(select(PreAudit)).all()
    late = [p for p in pre if p.status != "delivered" and p.due_at and p.due_at < now()]
    pilots = db.scalars(select(Pilot).where(Pilot.status != "cancelled")).all()
    return {"counts": counts, "total": sum(counts.values()),
            "preaudits": {"total": len(pre), "delivered": sum(1 for p in pre if p.status == "delivered"),
                          "overdue_sla": [p.id for p in late]},
            "pilots": {"total": len(pilots), "booked_eur": round(sum(p.price_eur for p in pilots), 2),
                       "deposits_paid": sum(1 for p in pilots if p.deposit_paid_at)}}


@router.get("/prospects/export.csv")
def export_prospects(db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["company", "tier", "track", "country", "hub", "segment", "persona", "status", "next_step",
                "next_step_at", "verified", "notes"])
    for p in db.scalars(select(Prospect).order_by(Prospect.tier, Prospect.company)).all():
        w.writerow([p.company, p.tier, p.track, p.country, p.hub, p.segment, p.persona, p.status, p.next_step,
                    p.next_step_at.date() if p.next_step_at else "", p.verified, (p.notes or "").replace("\n", " ")])
    audit(db, user, "prospects_export", "prospect", "csv")
    db.commit()
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="prospects.csv"'})


class WorkspaceIn(BaseModel):
    buyer_email: str | None = None


@router.post("/prospects/{pid}/workspace")
def create_workspace(pid: int, body: WorkspaceIn, db: DB, user: Annotated[User, Depends(require("admin"))]):
    """Create the client's organization (and optionally the first buyer login) for a prospect."""
    p = db.get(Prospect, pid)
    if not p:
        raise HTTPException(404, "Prospect not found")
    org = db.get(Organization, p.organization_id) if p.organization_id else None
    if org is None:
        org = db.scalars(select(Organization).where(Organization.name == p.company)).first()
    if org is None:
        org = Organization(name=p.company[:200])
        db.add(org)
        db.flush()
    p.organization_id = org.id
    out: dict[str, Any] = {"organization_id": org.id, "organization": org.name}
    if body.buyer_email:
        email = body.buyer_email.strip().lower()
        if db.scalars(select(User).where(User.email == email)).first():
            raise HTTPException(409, "A user with this email already exists")
        temp = secrets.token_urlsafe(9)
        db.add(User(email=email, password_hash=hash_password(temp), role="buyer", organization_id=org.id,
                    must_change_password=True))
        out.update({"buyer_email": email, "temp_password": temp,
                    "note": "Shown once. The user must change it at first login."})
    _log(p, user, f"workspace created (org {org.id})")
    audit(db, user, "workspace_create", "prospect", p.id, None, {"organization_id": org.id})
    db.commit()
    return out


# ---------------- pricing, pilots, usage ----------------
class QuoteIn(BaseModel):
    plots: int = Field(ge=1, le=100000)
    field_plots: int = Field(default=0, ge=0)
    sar_cases: int = Field(default=0, ge=0)
    deposit_pct: int | None = Field(default=None, ge=0, le=100)


@router.get("/pricing")
def get_pricing(user: Annotated[User, Depends(STAFF_ONLY)]):
    s = get_settings()
    return {"pilot_min_plots": s.pilot_min_plots, "pilot_max_plots": s.pilot_max_plots,
            "pilot_min_price_eur": s.pilot_min_price_eur, "pilot_max_price_eur": s.pilot_max_price_eur,
            "deposit_pct": s.pilot_deposit_pct, "field_plot_eur": s.field_plot_eur, "sar_case_eur": s.sar_case_eur,
            "tier_b_year_eur": s.tier_b_year_eur, "preaudit_sla_hours": s.preaudit_sla_hours}


@router.post("/pricing/quote")
def make_quote(body: QuoteIn, user: Annotated[User, Depends(STAFF_ONLY)]):
    return pricing.quote(body.plots, body.field_plots, body.sar_cases, body.deposit_pct)


def pilot_out(p: Pilot) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "prospect_id": p.prospect_id, "organization_id": p.organization_id,
            "status": p.status, "plots_committed": p.plots_committed, "price_eur": p.price_eur,
            "deposit_pct": p.deposit_pct, "deposit_paid_at": p.deposit_paid_at.isoformat() if p.deposit_paid_at
            else None, "quote": p.quote, "notes": p.notes, "created_at": p.created_at.isoformat()}


class PilotIn(BaseModel):
    prospect_id: int | None = None
    organization_id: int | None = None
    name: str = ""
    plots: int = Field(default=50, ge=1)
    field_plots: int = Field(default=0, ge=0)
    sar_cases: int = Field(default=0, ge=0)
    deposit_pct: int | None = Field(default=None, ge=0, le=100)
    preaudit_id: int | None = None


@router.post("/pilots")
def create_pilot(body: PilotIn, db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    pr = db.get(Prospect, body.prospect_id) if body.prospect_id else None
    org_id = body.organization_id or (pr.organization_id if pr else None)
    pa = db.get(PreAudit, body.preaudit_id) if body.preaudit_id else None
    org_id = org_id or (pa.organization_id if pa else None)
    if org_id is None or not db.get(Organization, org_id):
        raise HTTPException(422, "organization required: create the workspace for the prospect first")
    q = pricing.quote(body.plots, body.field_plots, body.sar_cases, body.deposit_pct)
    name = body.name or f"Pilot {pr.company if pr else org_id}"
    p = Pilot(name=name, prospect_id=pr.id if pr else None, organization_id=org_id, plots_committed=body.plots,
              quote=q, price_eur=q["total_eur"], deposit_pct=q["deposit_pct"], created_by_id=user.id)
    db.add(p)
    if pr:
        pr.status = "pilot_proposed"
        _log(pr, user, f"pilot proposed: EUR {q['total_eur']:,.0f}")
    db.flush()
    audit(db, user, "pilot_create", "pilot", p.id, None, {"price_eur": p.price_eur})
    db.commit()
    return pilot_out(p)


@router.get("/pilots")
def list_pilots(db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    return [pilot_out(p) for p in db.scalars(select(Pilot).order_by(Pilot.id.desc())).all()]


class PilotPatch(BaseModel):
    status: str | None = None
    notes: str | None = None
    deposit_paid: bool | None = None


@router.patch("/pilots/{pid}")
def patch_pilot(pid: int, body: PilotPatch, db: DB, user: Annotated[User, Depends(require("admin"))]):
    p = db.get(Pilot, pid)
    if not p:
        raise HTTPException(404, "Pilot not found")
    before = {"status": p.status, "deposit_paid_at": str(p.deposit_paid_at)}
    if body.status is not None:
        if body.status not in PILOT_STATUSES:
            raise HTTPException(422, f"status must be one of {PILOT_STATUSES}")
        p.status = body.status
    if body.deposit_paid is not None:
        p.deposit_paid_at = now() if body.deposit_paid else None
        if body.deposit_paid and p.status == "proposed":
            p.status = "deposit_paid"
    if body.notes is not None:
        p.notes = body.notes
    pr = db.get(Prospect, p.prospect_id) if p.prospect_id else None
    if pr and p.status in ("deposit_paid", "running", "delivered", "invoiced"):
        pr.status = "pilot_won"
    audit(db, user, "pilot_update", "pilot", p.id, before, {"status": p.status})
    db.commit()
    return pilot_out(p)


@router.get("/pilots/{pid}/proposal.pdf")
def proposal(pid: int, db: DB, user: Annotated[User, Depends(STAFF_ONLY)]):
    p = db.get(Pilot, pid)
    if not p:
        raise HTTPException(404, "Pilot not found")
    org = db.get(Organization, p.organization_id)
    pa = db.scalars(select(PreAudit).where(PreAudit.organization_id == p.organization_id,
                                           PreAudit.status == "delivered").order_by(PreAudit.id.desc())).first()
    pdf = proposal_pdf(org.name if org else "Client", p.name, p.quote, pa.summary if pa else None,
                       get_settings().preaudit_sla_hours)
    audit(db, user, "proposal_export", "pilot", p.id)
    db.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="proposal-{p.id}.pdf"'})


@router.get("/usage")
def usage(db: DB, user: Annotated[User, Depends(current_user)], organization_id: int | None = None):
    if user.role == "field_partner":
        raise HTTPException(403, "Not allowed")
    org_id = user.organization_id if user.role == "buyer" else (organization_id or user.organization_id)
    s = get_settings()
    plots = db.scalar(select(func.count()).select_from(Plot).where(Plot.organization_id == org_id)) or 0
    batches = db.scalars(select(PreAudit).where(PreAudit.organization_id == org_id)).all()
    caps = db.scalar(select(func.count()).select_from(FieldCapture).join(Plot, Plot.id == FieldCapture.plot_id)
                     .where(Plot.organization_id == org_id)) or 0
    cases = db.scalar(select(func.count()).select_from(Alert).join(Plot, Plot.id == Alert.plot_id)
                      .where(Plot.organization_id == org_id, Alert.state != "new")) or 0
    return {"organization_id": org_id, "plots": plots, "preaudits": len(batches),
            "preaudit_plots": sum(int(b.summary.get("plots", 0)) for b in batches),
            "field_captures": caps, "disputed_cases_decided": cases,
            "estimate_eur": {"field": caps * s.field_plot_eur, "sar": cases * s.sar_case_eur,
                             "total": caps * s.field_plot_eur + cases * s.sar_case_eur},
            "note": "Indicative usage for invoicing; one signed capture = one field-verified plot, one decided "
                    "alert = one disputed-plot case. Review before invoicing."}


@router.get("/outreach/templates")
def outreach(user: Annotated[User, Depends(STAFF_ONLY)]):
    return json.loads((DATA / "outreach.json").read_text("utf-8"))
