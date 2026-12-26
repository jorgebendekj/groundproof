"""Pilot pricing. Numbers come from Settings (go-to-market pack assumptions), never hard-coded in the UI."""
from __future__ import annotations

from typing import Any

from .config import get_settings


def pilot_price(plots: int) -> tuple[float, str]:
    s = get_settings()
    lo_n, hi_n = s.pilot_min_plots, s.pilot_max_plots
    lo, hi = s.pilot_min_price_eur, s.pilot_max_price_eur
    if plots <= lo_n:
        return lo, "minimum pilot package"
    if plots <= hi_n:
        return round(lo + (plots - lo_n) * (hi - lo) / (hi_n - lo_n), 2), "linear between package bounds"
    return round(hi + (plots - hi_n) * s.pilot_extra_plot_eur, 2), "above package range: indicative, needs custom quote"


def quote(plots: int, field_plots: int = 0, sar_cases: int = 0, deposit_pct: int | None = None) -> dict[str, Any]:
    s = get_settings()
    base, basis = pilot_price(max(plots, 0))
    dep = s.pilot_deposit_pct if deposit_pct is None else deposit_pct
    lines: list[dict[str, Any]] = [{"item": "pilot", "label": f"Pre-audit pilot, {plots} plots", "qty": plots, "unit_eur": None,
              "total_eur": base, "basis": basis}]
    if field_plots:
        lines.append({"item": "field", "label": "Field verification (signed GNSS + photo evidence)",
                      "qty": field_plots, "unit_eur": s.field_plot_eur, "total_eur": field_plots * s.field_plot_eur})
    if sar_cases:
        lines.append({"item": "sar", "label": "Disputed-plot radar (SAR) resolution", "qty": sar_cases,
                      "unit_eur": s.sar_case_eur, "total_eur": sar_cases * s.sar_case_eur})
    total = round(sum(float(x["total_eur"] or 0) for x in lines), 2)
    return {"lines": lines, "total_eur": total, "currency": "EUR", "deposit_pct": dep,
            "deposit_eur": round(total * dep / 100, 2), "vat": "excluded",
            "follow_on": {"tier_b_year_eur": s.tier_b_year_eur, "field_plot_eur": s.field_plot_eur,
                          "sar_case_eur": s.sar_case_eur},
            "assumptions": ["Prices are editable in .env (PILOT_*, FIELD_PLOT_EUR, SAR_CASE_EUR).",
                            f"Above {s.pilot_max_plots} plots the per-plot rate is an assumption, not from research."]}
