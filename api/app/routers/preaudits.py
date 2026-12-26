"""Pre-audit batches: upload, rules, report (JSON/PDF), DDS-ready GeoJSON, delivery."""
from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import geo, preaudit_service
from ..config import get_settings
from ..db import get_db
from ..evidence import preaudit_report as rep
from ..models import Organization, PreAudit, Prospect, User
from ..security import audit, require
from .common import STAFF

router = APIRouter(prefix="/preaudits")
DB = Annotated[Session, Depends(get_db)]
ANY = require("admin", "analyst", "buyer")
MAX_UPLOAD = 25 * 1024 * 1024


def pa_out(pa: PreAudit, staff: bool) -> dict[str, Any]:
    out: dict[str, Any] = {"id": pa.id, "name": pa.name, "status": pa.status, "anonymize": pa.anonymize,
                           "language": pa.language, "summary": pa.summary, "created_at": pa.created_at.isoformat(),
                           "due_at": pa.due_at.isoformat() if pa.due_at else None,
                           "delivered_at": pa.delivered_at.isoformat() if pa.delivered_at else None,
                           "organization_id": pa.organization_id, "prospect_id": pa.prospect_id,
                           "dds_reference": pa.dds_reference, "commodity": pa.commodity, "country": pa.country}
    if staff:
        out["share_token"] = pa.share_token
        out["contact"] = pa.contact
    return out


def get_visible(db: Session, user: User, pa_id: int) -> PreAudit:
    pa = db.get(PreAudit, pa_id)
    if not pa:
        raise HTTPException(404, "Pre-audit not found")
    if user.role == "buyer" and (pa.organization_id != user.organization_id or pa.status != "delivered"):
        raise HTTPException(404, "Pre-audit not found")
    if user.role == "field_partner":
        raise HTTPException(403, "Not allowed")
    return pa


@router.post("")
async def create(db: DB, bg: BackgroundTasks, user: Annotated[User, Depends(ANY)],
                 file: Annotated[UploadFile, File()], name: Annotated[str, Form()] = "",
                 anonymize: Annotated[bool, Form()] = True, language: Annotated[str, Form()] = "en",
                 commodity: Annotated[str, Form()] = "soy", country: Annotated[str, Form()] = "BR",
                 organization_id: Annotated[int | None, Form()] = None,
                 prospect_id: Annotated[int | None, Form()] = None,
                 auto_deliver: Annotated[bool, Form()] = False):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File too large")
    staff = user.role in STAFF
    org_id = organization_id if staff and organization_id else user.organization_id
    if org_id is None or not db.get(Organization, org_id):
        raise HTTPException(422, "organization_id required")
    if prospect_id and (not staff or not db.get(Prospect, prospect_id)):
        raise HTTPException(422, "Unknown prospect")
    try:
        pa = preaudit_service.create_batch(
            db, user, org_id=org_id, name=name or (file.filename or "Pre-audit"), filename=file.filename or "",
            data=data, anonymize=anonymize, language=language, commodity=commodity, country=country,
            prospect_id=prospect_id if staff else None)
    except geo.IngestError as e:
        raise HTTPException(422, str(e)) from e
    # clients get results straight away; staff batches wait for review unless auto_deliver is ticked
    bg.add_task(preaudit_service.process_in_background, pa.id, user.id, auto_deliver or not staff)
    return pa_out(pa, staff)


@router.get("")
def list_batches(db: DB, user: Annotated[User, Depends(ANY)]):
    q = select(PreAudit).order_by(PreAudit.id.desc())
    if user.role == "buyer":
        q = q.where(PreAudit.organization_id == user.organization_id, PreAudit.status == "delivered")
    return [pa_out(p, user.role in STAFF) for p in db.scalars(q).all()]


@router.get("/{pa_id}")
def get_batch(pa_id: int, db: DB, user: Annotated[User, Depends(ANY)], lang: str | None = None):
    pa = get_visible(db, user, pa_id)
    audit(db, user, "preaudit_view", "preaudit", pa.id)
    db.commit()
    r = rep.report_json(db, pa, lang)
    r["batch"]["id"] = pa.id
    if user.role in STAFF:
        r["share_token"] = pa.share_token
        r["contact"] = pa.contact
    return r


@router.get("/{pa_id}/report.pdf")
def report_pdf(pa_id: int, db: DB, user: Annotated[User, Depends(ANY)], lang: str | None = None):
    pa = get_visible(db, user, pa_id)
    audit(db, user, "preaudit_export_pdf", "preaudit", pa.id)
    db.commit()
    return Response(rep.report_pdf(db, pa, lang), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="preaudit-{pa.id}.pdf"'})


@router.get("/{pa_id}/dds.geojson")
def dds_export(pa_id: int, db: DB, user: Annotated[User, Depends(ANY)], include_review: bool = False):
    pa = get_visible(db, user, pa_id)
    audit(db, user, "preaudit_export_geojson", "preaudit", pa.id, None, {"include_review": include_review})
    db.commit()
    return Response(json.dumps(rep.dds_geojson(db, pa, include_review)),
                    media_type="application/geo+json",
                    headers={"Content-Disposition": f'attachment; filename="dds-geolocation-{pa.id}.geojson"'})


@router.post("/{pa_id}/deliver")
def deliver(pa_id: int, db: DB, user: Annotated[User, Depends(require(*STAFF))]):
    pa = get_visible(db, user, pa_id)
    try:
        preaudit_service.deliver(db, pa, user)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return pa_out(pa, True)


@router.post("/{pa_id}/reprocess")
def reprocess(pa_id: int, db: DB, user: Annotated[User, Depends(require(*STAFF))]):
    pa = get_visible(db, user, pa_id)
    preaudit_service.process_batch(db, pa, user)
    return pa_out(pa, True)


class PatchIn(BaseModel):
    dds_reference: str | None = Field(default=None, max_length=100)
    language: str | None = None


@router.patch("/{pa_id}")
def patch(pa_id: int, body: PatchIn, db: DB, user: Annotated[User, Depends(ANY)]):
    pa = get_visible(db, user, pa_id)
    before = {"dds_reference": pa.dds_reference, "language": pa.language}
    if body.dds_reference is not None:
        pa.dds_reference = body.dds_reference.strip() or None
    if body.language in ("en", "pl", "de", "es"):
        pa.language = body.language
    audit(db, user, "preaudit_update", "preaudit", pa.id, before,
          {"dds_reference": pa.dds_reference, "language": pa.language})
    db.commit()
    return pa_out(pa, user.role in STAFF)


@router.get("/{pa_id}/share-link")
def share_link(pa_id: int, db: DB, user: Annotated[User, Depends(require(*STAFF))]):
    pa = get_visible(db, user, pa_id)
    if not pa.share_token:
        raise HTTPException(409, "Not delivered yet")
    base = get_settings().public_base_url.rstrip("/")
    return {"path": f"/request/status.html?t={pa.share_token}", "url": f"{base}/request/status.html?t={pa.share_token}"
            if base else None}
