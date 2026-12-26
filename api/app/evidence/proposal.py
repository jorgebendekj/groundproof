"""One-page pilot proposal PDF (English). A draft for the seller to review: wording is evidence, not certification."""
from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models import now
from .preaudit_report import _fonts


def proposal_pdf(company: str, pilot_name: str, quote: dict[str, Any], summary: dict[str, Any] | None,
                 sla_hours: int) -> bytes:
    reg, bold = _fonts()
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName=bold, fontSize=18)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName=bold, fontSize=11, spaceBefore=8)
    b = ParagraphStyle("b", parent=ss["BodyText"], fontName=reg, fontSize=9, leading=12)
    sm = ParagraphStyle("s", parent=b, fontSize=7.5, leading=10, textColor=colors.HexColor("#555555"))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Pilot proposal {company}", author="GroundProof")
    el: list[Any] = [Paragraph("EUDR plot verification pilot: proposal (draft)", h1),
                     Paragraph(f"Prepared for <b>{company}</b> | {pilot_name} | {now():%Y-%m-%d}", b), Spacer(1, 6)]
    if summary and summary.get("plots"):
        el += [Paragraph("What the free pre-audit found", h2),
               Paragraph(f"{summary.get('plots')} plots screened: {summary.get('pass', 0)} pass, "
                         f"{summary.get('review', 0)} to review, {summary.get('fail', 0)} fail "
                         f"({summary.get('dds_ready_pct', 0)}% ready for DDS). "
                         f"{summary.get('escalate_field', 0)} plots need field verification and "
                         f"{summary.get('escalate_sar', 0)} need radar re-analysis.", b)]
    el += [Paragraph("Scope", h2), Paragraph(
        "1. Polygon deduplication and overlap detection across suppliers. 2. Metadata and geometry pre-audit against "
        "the data a Due Diligence Statement needs. 3. Cut-off check (31 Dec 2020) with Sentinel-based monitoring. "
        "4. Exception list; disputed plots escalated to signed field evidence (GNSS + photo, C2PA-style manifest) or "
        "radar (SAR) re-analysis. 5. Exportable evidence packs (PDF + JSON) and DDS-ready geolocation GeoJSON.", b),
        Paragraph("Price", h2)]
    rows: list[list[Any]] = [["Item", "Qty", "Unit (EUR)", "Total (EUR)"]]
    for ln in quote["lines"]:
        rows.append([Paragraph(ln["label"], b), ln["qty"], f"{ln['unit_eur']:,.0f}" if ln["unit_eur"] else "package",
                     f"{ln['total_eur']:,.2f}"])
    rows.append(["", "", "Total (excl. VAT)", f"{quote['total_eur']:,.2f}"])
    rows.append(["", "", f"Deposit {quote['deposit_pct']}%", f"{quote['deposit_eur']:,.2f}"])
    t = Table(rows, colWidths=[88 * mm, 16 * mm, 34 * mm, 34 * mm])
    t.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), reg), ("FONTNAME", (0, 0), (-1, 0), bold),
                           ("FONTSIZE", (0, 0), (-1, -1), 9), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
                           ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc"))]))
    el += [t, Paragraph("Service levels", h2),
           Paragraph(f"Pre-audit results within {sla_hours} hours of receiving a complete file. Field verification "
                     "scheduled with local partners once plots are agreed. Data is treated as buyer data: stored in "
                     "the EU/locally, access logged, no third-party analytics.", b), Spacer(1, 8),
           Paragraph("This proposal is a draft for review. Deliverables are evidence to support due diligence under "
                     "Regulation (EU) 2023/1115; they are not a certification and do not replace the operator's own "
                     "Due Diligence Statement. Prices exclude VAT. Terms to be confirmed in a signed agreement.", sm)]
    doc.build(el)
    return buf.getvalue()
