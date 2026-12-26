"""Unauthenticated endpoints: the 'free 48-hour pre-audit' intake form and the status/report page for the requester.

Abuse controls: size cap, row cap, per-IP rate limit, honeypot field, explicit consent, nothing is delivered until
a human reviews it, and the status token is unguessable.
"""
from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import geo, mailer, preaudit_service
from ..config import get_settings
from ..db import get_db
from ..evidence import preaudit_report as rep
from ..models import INBOUND_ORG_SUFFIX, Organization, PreAudit, Prospect, now
from ..security import audit, client_ip, rate_limit

router = APIRouter(prefix="/public")
DB = Annotated[Session, Depends(get_db)]
MAX_PUBLIC_BYTES = 2 * 1024 * 1024


@router.get("/config")
def config():
    s = get_settings()
    return {"enabled": s.public_intake_enabled, "max_plots": s.public_intake_max_plots,
            "sla_hours": s.preaudit_sla_hours, "languages": ["en", "pl", "de", "es"]}


@router.post("/preaudit-request")
async def request_preaudit(request: Request, db: DB, bg: BackgroundTasks, file: Annotated[UploadFile, File()],
                           company: Annotated[str, Form()], contact_name: Annotated[str, Form()],
                           email: Annotated[str, Form()], consent: Annotated[bool, Form()] = False,
                           commodity: Annotated[str, Form()] = "soy", country: Annotated[str, Form()] = "BR",
                           language: Annotated[str, Form()] = "en", website: Annotated[str, Form()] = ""):
    s = get_settings()
    if not s.public_intake_enabled:
        raise HTTPException(404, "Not available")
    if website:  # honeypot: humans leave it empty
        return {"status": "received", "token": "x"}
    rate_limit(f"intake:{client_ip(request)}", 5, 3600)
    if not consent:
        raise HTTPException(422, "Please confirm the file contains no personal data and you may share it")
    if "@" not in email or len(company.strip()) < 2:
        raise HTTPException(422, "Company and a valid email are required")
    data = await file.read()
    if len(data) > MAX_PUBLIC_BYTES:
        raise HTTPException(413, "File too large (2 MB max). Send a sample of 10 to 20 plots.")
    try:
        feats = geo.parse_upload(file.filename or "", data)
    except geo.IngestError as e:
        raise HTTPException(422, str(e)) from e
    if len(feats) > s.public_intake_max_plots:
        raise HTTPException(422, f"The free pre-audit covers up to {s.public_intake_max_plots} plots; "
                                 f"you sent {len(feats)}. Send a sample of 10 to 20.")
    company = company.strip()[:150]
    org_name = f"{company}{INBOUND_ORG_SUFFIX}"
    org = db.scalars(select(Organization).where(Organization.name == org_name)).first()
    if org is None:
        org = Organization(name=org_name)
        db.add(org)
        db.flush()
    pr = db.scalars(select(Prospect).where(Prospect.company == company, Prospect.source == "inbound")).first()
    if pr is None:
        pr = Prospect(company=company, tier="1", track="primary_operator", status="preaudit_running",
                      source="inbound", organization_id=org.id, country=None,
                      contacts=[{"name": contact_name[:100], "email": email[:200]}],
                      activity=[{"at": now().isoformat(), "by": "public form", "text": "requested free pre-audit"}])
        db.add(pr)
        db.flush()
    try:
        pa = preaudit_service.create_batch(
            db, None, org_id=org.id, name=f"{company}: free pre-audit", filename=file.filename or "upload",
            data=data, anonymize=True, language=language, commodity=commodity[:30], country=country[:2].upper(),
            prospect_id=pr.id, contact={"name": contact_name[:100], "email": email[:200], "company": company})
    except geo.IngestError as e:
        raise HTTPException(422, str(e)) from e
    pa.share_token = secrets.token_urlsafe(32)
    audit(db, None, "public_preaudit_request", "preaudit", pa.id, None, {"company": company})
    db.commit()
    bg.add_task(preaudit_service.process_in_background, pa.id, None, False)
    try:
        mailer.send(s.admin_email, f"New pre-audit request: {company}",
                    f"{contact_name} <{email}> from {company} sent {len(feats)} plots. Due {pa.due_at} UTC.")
    except Exception:  # noqa: BLE001
        pass
    return {"status": "received", "token": pa.share_token, "due_at": pa.due_at.isoformat() + "Z" if pa.due_at else None,
            "sla_hours": s.preaudit_sla_hours}


def _by_token(db: Session, token: str) -> PreAudit:
    pa = db.scalars(select(PreAudit).where(PreAudit.share_token == token)).first() if len(token) >= 20 else None
    if not pa:
        raise HTTPException(404, "Not found")
    return pa


@router.get("/preaudit/{token}")
def status(token: str, db: DB, lang: str | None = None):
    pa = _by_token(db, token)
    out: dict[str, object] = {"name": pa.name, "received_at": pa.created_at.isoformat() + "Z",
                              "due_at": pa.due_at.isoformat() + "Z" if pa.due_at else None,
                              "status": "delivered" if pa.status == "delivered" else "in_progress"}
    if pa.status == "delivered":
        r = rep.report_json(db, pa, lang)
        out["summary"] = pa.summary
        out["plots"] = r["plots"]
        out["disclaimer"] = r["disclaimer"]
    return out


@router.get("/preaudit/{token}/report.pdf")
def public_pdf(token: str, db: DB, lang: str | None = None):
    pa = _by_token(db, token)
    if pa.status != "delivered":
        raise HTTPException(409, "Report not ready yet")
    return Response(rep.report_pdf(db, pa, lang), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="preaudit-{pa.id}.pdf"'})
