"""Yearly summary: month by month, categories compared with the year before, dividends, net worth change."""
import io
from datetime import date

import pandas as pd

from ..models import Asset, AssetTransaction
from ..utils import ZERO, ApiError, D
from . import fx_service, report_service as rs

FEE_CATEGORIES = ("loan interest", "credit card fees")
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _pct_change(now, before):
    return float((now - before) / before * 100) if before and before > 0 else None


def _net_worth_at(user_id, day, today):
    """Net worth at the end of `day`, or None when that day is still in the future."""
    if day > today:
        return None
    return rs.net_worth(user_id, None if day >= today else day)["net_worth"]


def _dividends(user_id, first, nxt):
    total = ZERO
    assets = {a.id: a for a in Asset.query.filter_by(user_id=user_id).all()}
    rows = AssetTransaction.query.filter(
        AssetTransaction.type == "dividend", AssetTransaction.asset_id.in_(list(assets) or [0]),
        AssetTransaction.trx_date >= first, AssetTransaction.trx_date < nxt,
    ).all()
    for r in rows:
        cur = (assets[r.asset_id].currency_code or "IDR").upper()
        total += fx_service.to_base(user_id, D(r.quantity) * D(r.price_per_unit), cur, r.trx_date)
    return total


def yearly(user_id, year):
    if not 1990 <= year <= 2200:
        raise ApiError("Choose a year between 1990 and 2200")
    today = date.today()
    first, nxt = date(year, 1, 1), date(year + 1, 1, 1)
    pfirst = date(year - 1, 1, 1)

    months = rs.monthly_trend(user_id, 12, date(year, 12, 31))  # Jan..Dec of that year
    elapsed = 12 if year < today.year else (today.month if year == today.year else 0)
    for i, m in enumerate(months):
        m["name"] = MONTH_NAMES[i]
        m["savings_rate"] = float(m["net"] / m["income"] * 100) if m["income"] > 0 else None
        m["is_future"] = i >= elapsed

    cur, prev = rs.summary(user_id, first, nxt), rs.summary(user_id, pfirst, first)
    exp, inc = rs.by_category(user_id, first, nxt, "expense"), rs.by_category(user_id, first, nxt, "income")
    prev_exp = rs.by_category(user_id, pfirst, first, "expense")
    prev_by_name = {g["name"]: g["total"] for g in prev_exp["items"]}
    div = max(elapsed, 1)
    for g in exp["items"]:
        g["monthly_average"] = g["total"] / div
        g["previous_total"] = prev_by_name.get(g["name"], ZERO)
        g["change_percent"] = _pct_change(g["total"], g["previous_total"])
    for g in inc["items"]:
        g["monthly_average"] = g["total"] / div

    fees = ZERO
    for g in exp["items"]:
        if g["name"].strip().lower() in FEE_CATEGORIES:
            fees += g["total"]
        fees += sum((c["total"] for c in g["children"] if c["name"].strip().lower() in FEE_CATEGORIES), ZERO)

    nw_start = _net_worth_at(user_id, date(year - 1, 12, 31), today)
    nw_end = _net_worth_at(user_id, date(year, 12, 31) if year < today.year else today, today)
    return {
        "year": year,
        "months": months,
        "months_counted": elapsed,
        "totals": {
            "income": cur["income"], "expense": cur["expense"], "net": cur["net"], "savings_rate": cur["savings_rate"],
            "avg_monthly_income": cur["income"] / div, "avg_monthly_expense": cur["expense"] / div,
            "asset_invested": cur["asset_invested"],
        },
        "previous": {
            "year": year - 1, "income": prev["income"], "expense": prev["expense"], "net": prev["net"],
            "income_change": _pct_change(cur["income"], prev["income"]), "expense_change": _pct_change(cur["expense"], prev["expense"]),
        },
        "expense_categories": exp["items"], "expense_total": exp["total"],
        "income_categories": inc["items"], "income_total": inc["total"],
        "groups": rs.by_group(user_id, first, nxt),
        "dividends": _dividends(user_id, first, nxt),
        "interest_and_fees": fees,
        "net_worth": {
            "start": nw_start, "end": nw_end,
            "change": (nw_end - nw_start) if nw_start is not None and nw_end is not None else None,
        },
        "biggest_expense_month": max((m for m in months if not m["is_future"]), key=lambda m: m["expense"], default=None),
    }


def workbook(user_id, year):
    """The same numbers as an Excel file (sheets: Summary, Months, Expenses, Income)."""
    d = yearly(user_id, year)
    t = d["totals"]
    summary = pd.DataFrame([
        ("Year", year), ("Income", float(t["income"])), ("Expenses", float(t["expense"])), ("Saved (income - expenses)", float(t["net"])),
        ("Savings rate %", None if t["savings_rate"] is None else round(float(t["savings_rate"]), 1)),
        ("Average monthly expense", float(t["avg_monthly_expense"])), ("Money put into assets (net)", float(t["asset_invested"])),
        ("Dividends received", float(d["dividends"])), ("Loan interest and card fees", float(d["interest_and_fees"])),
        ("Net worth at start", None if d["net_worth"]["start"] is None else float(d["net_worth"]["start"])),
        ("Net worth at end", None if d["net_worth"]["end"] is None else float(d["net_worth"]["end"])),
    ], columns=["Item", "Value"])
    months = pd.DataFrame([{"Month": m["name"], "Income": float(m["income"]), "Expenses": float(m["expense"]), "Saved": float(m["net"]),
                            "Savings rate %": None if m["savings_rate"] is None else round(m["savings_rate"], 1)} for m in d["months"]])

    def cats(items):
        rows = []
        for g in items:
            rows.append({"Category": g["name"], "Subcategory": "", "Total": float(g["total"]), "Monthly average": float(g["monthly_average"])})
            rows += [{"Category": g["name"], "Subcategory": c["name"], "Total": float(c["total"]), "Monthly average": float(c["total"] / max(d["months_counted"], 1))}
                     for c in g["children"]]
        return pd.DataFrame(rows, columns=["Category", "Subcategory", "Total", "Monthly average"])

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xl:
        summary.to_excel(xl, sheet_name="Summary", index=False)
        months.to_excel(xl, sheet_name="Months", index=False)
        cats(d["expense_categories"]).to_excel(xl, sheet_name="Expenses", index=False)
        cats(d["income_categories"]).to_excel(xl, sheet_name="Income", index=False)
        for ws in xl.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(c.value or "")) for c in col) + 2))
    buf.seek(0)
    return buf
