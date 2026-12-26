"""Pre-audit report (JSON + PDF) and DDS-ready geolocation export."""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from shapely.geometry import mapping, shape
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics.preaudit import RULES_VERSION
from ..models import PreAudit, PreAuditItem, now
from .i18n import NEXT_STEP, UI, lang_of, render_finding

FONT_DIR = Path(__file__).parent / "fonts"
_fonts_ready = False


def _fonts() -> tuple[str, str]:
    global _fonts_ready
    if not _fonts_ready:
        pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
        _fonts_ready = True
    return "DejaVu", "DejaVu-Bold"


def display_ref(pa: PreAudit, it: PreAuditItem) -> str:
    return it.pseudonym if pa.anonymize else (it.source_ref or it.pseudonym)


def items_of(db: Session, pa: PreAudit) -> list[PreAuditItem]:
    return list(db.scalars(select(PreAuditItem).where(PreAuditItem.preaudit_id == pa.id)
                           .order_by(PreAuditItem.row_index)).all())


def report_json(db: Session, pa: PreAudit, lang: str | None = None) -> dict[str, Any]:
    lang = lang_of(lang or pa.language)
    items = items_of(db, pa)
    ref_map = {it.pseudonym: display_ref(pa, it) for it in items}
    rows = []
    for it in items:
        rows.append({
            "ref": display_ref(pa, it), "verdict": it.verdict, "escalation": it.escalation,
            "area_ha": it.metrics.get("area_ha"), "lat": it.metrics.get("lat"), "lon": it.metrics.get("lon"),
            "cutoff_status": it.metrics.get("cutoff_status"),
            "findings": [{"code": f["code"], "severity": f["severity"], "params": f.get("params", {}),
                          "text": render_finding(f, lang, ref_map)} for f in it.findings],
        })
    return {
        "disclaimer": UI[lang]["disclaimer"], "language": lang, "batch": {
            "id": pa.id, "name": pa.name, "status": pa.status, "created_at": pa.created_at.isoformat() + "Z",
            "due_at": pa.due_at.isoformat() + "Z" if pa.due_at else None,
            "delivered_at": pa.delivered_at.isoformat() + "Z" if pa.delivered_at else None,
            "anonymized": pa.anonymize, "commodity": pa.commodity, "country": pa.country,
            "dds_reference": pa.dds_reference},
        "summary": pa.summary, "parameters": pa.parameters, "rules_version": RULES_VERSION, "plots": rows,
    }


def dds_geojson(db: Session, pa: PreAudit, include_review: bool = False) -> dict[str, Any]:
    """Geolocation GeoJSON for plots without blocking findings: 6-decimal WGS84, polygons (points for <4 ha
    declared points). Property names follow the EU TRACES NT geolocation upload as we understand it
    (ProducerName, ProducerCountry, ProductionPlace, Area): confirm against the current EU spec before filing."""
    from ..models import Plot
    feats: list[dict[str, Any]] = []
    for it in items_of(db, pa):
        ok = it.verdict == "pass" or (include_review and it.verdict == "review")
        if not ok or not it.plot_id:
            continue
        plot = db.get(Plot, it.plot_id)
        if plot is None:
            continue
        g = shape(plot.geometry)
        geom = _round(mapping(g), 6)
        props = (plot.properties or {})
        producer = "" if pa.anonymize else str(props.get("producer") or props.get("supplier")
                                                 or plot.supplier.name or "")
        feats.append({"type": "Feature", "geometry": geom, "properties": {
            "ProducerName": producer, "ProducerCountry": plot.country or pa.country or "",
            "ProductionPlace": display_ref(pa, it), "Area": plot.area_ha if plot.area_ha is not None else "",
            "GroundProofVerdict": it.verdict}})
    return {"type": "FeatureCollection", "features": feats,
            "note": "Prepared with GroundProof pre-audit. Evidence to support due diligence; the operator files "
                    "the DDS and remains responsible for it."}


def _round(o: Any, nd: int) -> Any:
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, (list, tuple)):
        return [_round(x, nd) for x in o]
    if isinstance(o, dict):
        return {k: _round(v, nd) for k, v in o.items()}
    return o


def report_pdf(db: Session, pa: PreAudit, lang: str | None = None) -> bytes:
    lang = lang_of(lang or pa.language)
    T = UI[lang]
    nxt = NEXT_STEP[lang]
    reg, bold = _fonts()
    data = report_json(db, pa, lang)
    s = pa.summary or {}
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName=bold, fontSize=18, leading=22)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName=bold, fontSize=12, spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName=reg, fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=10, textColor=colors.HexColor("#444444"))
    cell = ParagraphStyle("c", parent=body, fontSize=7.5, leading=9.5)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=15 * mm,
                            bottomMargin=16 * mm, title=T["title"], author="GroundProof")

    def footer(c, d):
        c.saveState()
        c.setFont(reg, 7)
        c.setFillColor(colors.HexColor("#666666"))
        c.drawString(16 * mm, 9 * mm, f"GroundProof | {pa.name} | {RULES_VERSION}")
        c.drawRightString(A4[0] - 16 * mm, 9 * mm, f"{T['page']} {d.page}")
        c.restoreState()

    el: list[Any] = [Paragraph(T["title"], h1), Paragraph(T["subtitle"], body), Spacer(1, 4),
                     Paragraph(T["disclaimer"], small), Spacer(1, 6)]
    meta = [[T["batch"], pa.name], [T["generated"], now().strftime("%Y-%m-%d %H:%M UTC")],
            [T["plots"], str(s.get("plots", 0))], [T["rules"], RULES_VERSION]]
    t = Table(meta, colWidths=[40 * mm, 130 * mm])
    t.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), reg), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                           ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#555555")),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#dddddd"))]))
    el += [t, Paragraph(T["summary"], h2)]
    srows = [[T["pass"], s.get("pass", 0)], [T["review"], s.get("review", 0)], [T["fail"], s.get("fail", 0)],
             [T["dds_ready"], f"{s.get('pass', 0)} / {s.get('plots', 0)} ({s.get('dds_ready_pct', 0)}%)"],
             [T["esc_field"], s.get("escalate_field", 0)], [T["esc_sar"], s.get("escalate_sar", 0)]]
    st = Table(srows, colWidths=[90 * mm, 60 * mm])
    st.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), reg), ("FONTSIZE", (0, 0), (-1, -1), 9),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6f4ea")),
                            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#fff4e0")),
                            ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#fde8e8")),
                            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc"))]))
    el.append(st)
    codes = s.get("findings_by_code") or {}
    if codes:
        el.append(Paragraph(T["findings_by_type"], h2))
        ct = Table([[c, n] for c, n in sorted(codes.items(), key=lambda kv: -kv[1])], colWidths=[90 * mm, 20 * mm])
        ct.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), reg), ("FONTSIZE", (0, 0), (-1, -1), 8),
                                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#eeeeee"))]))
        el.append(ct)
    # exceptions
    exc = [p for p in data["plots"] if p["verdict"] != "pass"]
    el.append(Paragraph(f"{T['exceptions']} ({len(exc)})", h2))
    if pa.anonymize:
        el.append(Paragraph(T["anon"], small))
    if exc:
        rows: list[list[Any]] = [[T["plot"], T["verdict"], T["findings"], T["next"]]]
        for p in exc:
            nxt_txt = nxt["field"] if p["escalation"] == "field" else nxt["sar"] if p["escalation"] == "sar" \
                else nxt[p["verdict"]]
            rows.append([Paragraph(str(p["ref"]), cell), Paragraph(T[p["verdict"]], cell),
                         Paragraph("<br/>".join(f["text"].replace("&", "&amp;").replace("<", "&lt;")
                                                for f in p["findings"]) or T["none"], cell),
                         Paragraph(nxt_txt, cell)])
        et = Table(rows, colWidths=[24 * mm, 20 * mm, 96 * mm, 34 * mm], repeatRows=1)
        et.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, 0), bold), ("FONTSIZE", (0, 0), (-1, 0), 8),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc"))]))
        el.append(et)
    el += [Paragraph(T["method"], h2), Paragraph(T["method_text"], body), Paragraph(T["pilot"], h2),
           Paragraph(T["pilot_text"], body), Spacer(1, 4), Paragraph(T["dds_note"], small)]
    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
