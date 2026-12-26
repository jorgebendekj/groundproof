"""Pre-audit orchestration: ingest a batch, store plots, run rules + cut-off, deliver."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import geo
from .adapters.base import NotConfigured
from .analytics import preaudit as rules
from .config import get_settings
from .models import Plot, PreAudit, PreAuditItem, Prospect, Supplier, User, now
from .security import audit
from .services import latest_result, run_cutoff

# Properties kept when the batch is anonymised (no names/contacts). `scenario`/`clear_date` are demo-only keys.
SAFE_PROPS = {"commodity", "country", "country_code", "iso2", "production_date", "harvest_date", "harvest_year",
              "crop_year", "year", "area_ha", "area", "hectares", "ha", "scenario", "clear_date"}
MAX_ROWS = 5000


def _scalar_props(props: dict[str, Any], anonymize: bool) -> dict[str, Any]:
    keep = {k: v for k, v in props.items() if isinstance(v, (str, int, float, bool))}
    if anonymize:
        keep = {k: v for k, v in keep.items() if str(k).lower() in SAFE_PROPS}
    return keep


def create_batch(db: Session, user: User | None, *, org_id: int, name: str, filename: str, data: bytes,
                 anonymize: bool = True, language: str = "en", commodity: str = "soy", country: str = "BR",
                 prospect_id: int | None = None, contact: dict[str, Any] | None = None,
                 supplier_name: str = "Unnamed supplier") -> PreAudit:
    """Parse + store plots. Raises geo.IngestError for unreadable files. Rules run later (process_batch)."""
    feats = geo.parse_upload(filename, data)
    if len(feats) > MAX_ROWS:
        raise geo.IngestError(f"Too many rows ({len(feats)}); limit is {MAX_ROWS}")
    if not feats:
        raise geo.IngestError("File contains no features")
    s = get_settings()
    t0 = now()
    pa = PreAudit(name=name[:200], organization_id=org_id, prospect_id=prospect_id,
                  created_by_id=user.id if user else None, status="processing", anonymize=anonymize,
                  language=language if language in ("en", "pl", "de", "es") else "en", source_file=filename[:300],
                  commodity=commodity, country=country, contact=contact or {}, created_at=t0,
                  due_at=t0 + timedelta(hours=s.preaudit_sla_hours), parameters={**rules.PARAMS})
    db.add(pa)
    db.flush()
    sup_cache: dict[str, Supplier] = {}
    anon_idx: dict[str, int] = {}
    for i, f in enumerate(feats):
        v = geo.validate_feature(f, i)
        props = _scalar_props(v.props, anonymize)
        raw_sup = str(v.props.get("supplier") or v.props.get("producer") or supplier_name)
        if anonymize:
            k = anon_idx.setdefault(hashlib.sha256(raw_sup.encode()).hexdigest()[:12], len(anon_idx) + 1)
            sup_name = f"Anonymised supplier {k} (batch {pa.id})"
        else:
            sup_name = raw_sup
        pseud = f"PA{pa.id}-{i + 1:03d}"
        plot_id = None
        if v.geometry is not None:
            sup = sup_cache.get(sup_name) or db.scalars(select(Supplier).where(
                Supplier.name == sup_name, Supplier.organization_id == org_id)).first()
            if sup is None:
                sup = Supplier(name=sup_name, country=country, organization_id=org_id)
                db.add(sup)
                db.flush()
            sup_cache[sup_name] = sup
            plot = Plot(external_id=pseud if anonymize else v.external_id, supplier_id=sup.id,
                        organization_id=org_id, geometry=v.geometry, geom_type=v.geom_type,
                        commodity=str(props.get("commodity") or commodity),
                        country=str(props.get("country") or country), area_ha=v.area_ha, source_file=filename,
                        properties=props, validation_status=v.status, validation_notes=v.notes)
            db.add(plot)
            db.flush()
            plot_id = plot.id
        db.add(PreAuditItem(preaudit_id=pa.id, plot_id=plot_id, pseudonym=pseud, source_ref=v.external_id,
                            row_index=i, verdict="pending", findings=[],
                            metrics={"geom_status": v.status, "geom_notes": v.notes, "supplier": sup_name,
                                     "props": props}))
    if prospect_id:
        pr = db.get(Prospect, prospect_id)
        if pr and pr.status in ("new", "contacted", "replied", "call_booked"):
            pr.status = "preaudit_running"
    audit(db, user, "preaudit_create", "preaudit", pa.id, None, {"name": pa.name, "rows": len(feats),
                                                                  "anonymize": anonymize})
    db.commit()
    return pa


def process_batch(db: Session, pa: PreAudit, user: User | None = None, auto_deliver: bool = False) -> PreAudit:
    items = list(db.scalars(select(PreAuditItem).where(PreAuditItem.preaudit_id == pa.id)
                            .order_by(PreAuditItem.row_index)).all())
    inputs: list[rules.PlotInput] = []
    for it in items:
        plot = db.get(Plot, it.plot_id) if it.plot_id else None
        cutoff = None
        if plot is not None:
            res = latest_result(db, plot.id)
            if res is None:
                try:
                    res = run_cutoff(db, plot, user)
                except NotConfigured:
                    res = None  # no real data source configured: report "undetermined", never invent a value
            cutoff = ({"status": res.status, "confidence": res.confidence} if res is not None
                      else {"status": "undetermined", "confidence": 0.0})
        m = it.metrics
        inputs.append(rules.PlotInput(
            ref=it.pseudonym, geometry=plot.geometry if plot else None, props=dict(m.get("props") or {}),
            geom_status=m.get("geom_status", "valid"), geom_notes=list(m.get("geom_notes") or []),
            supplier=m.get("supplier"), country=(plot.country if plot else pa.country), cutoff=cutoff))
    verdicts = rules.audit_batch(inputs, pa.parameters or None)
    for it, v in zip(items, verdicts, strict=True):
        it.verdict, it.escalation = v.verdict, v.escalation
        it.findings = [f.as_dict() for f in v.findings]
        it.metrics = {**it.metrics, **v.metrics}
    pa.summary = rules.summarize(verdicts)
    pa.status = "ready_for_review"
    audit(db, user, "preaudit_process", "preaudit", pa.id, None, {"summary": pa.summary})
    db.commit()
    if auto_deliver:
        deliver(db, pa, user)
    return pa


def deliver(db: Session, pa: PreAudit, user: User | None) -> PreAudit:
    if pa.status == "processing":
        raise ValueError("Batch is still processing")
    pa.status = "delivered"
    pa.delivered_at = now()
    if not pa.share_token:
        pa.share_token = secrets.token_urlsafe(32)
    if pa.prospect_id:
        pr = db.get(Prospect, pa.prospect_id)
        if pr and pr.status in ("new", "contacted", "replied", "call_booked", "preaudit_running"):
            pr.status = "preaudit_delivered"
    audit(db, user, "preaudit_deliver", "preaudit", pa.id, None, {"token_issued": True})
    db.commit()
    return pa


def process_in_background(preaudit_id: int, user_id: int | None, auto_deliver: bool) -> None:
    """BackgroundTasks entry point (own session)."""
    from .db import SessionLocal
    with SessionLocal() as db:
        pa = db.get(PreAudit, preaudit_id)
        user = db.get(User, user_id) if user_id else None
        if pa is None:
            return
        try:
            process_batch(db, pa, user, auto_deliver)
        except Exception as e:  # noqa: BLE001
            db.rollback()
            pa = db.get(PreAudit, preaudit_id)
            if pa is not None:
                pa.status = "received"
                pa.summary = {"error": f"{type(e).__name__}: {e}"[:300]}
                db.commit()
