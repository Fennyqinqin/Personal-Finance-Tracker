"""Small pure helpers: no Flask and no database in here, so they are easy to test."""
import calendar
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
MICRO = Decimal("0.000001")
ZERO = Decimal("0")


class ApiError(Exception):
    """Raise this anywhere in a route/service. The app turns it into {"error": ...} + status."""

    def __init__(self, message, status=400, code=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code  # optional machine-readable reason, e.g. "over_limit"


# ---------------------------------------------------------------- numbers
def D(value):
    """Anything -> Decimal. None and '' become 0."""
    if value is None or value == "":
        return ZERO
    if isinstance(value, Decimal):
        return value
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ApiError(f"'{value}' is not a valid number")
    if not result.is_finite():
        raise ApiError(f"'{value}' is not a valid number")
    return result


def money(value, field="amount", allow_zero=False):
    """Validated money value with 2 decimals. Must be > 0 unless allow_zero."""
    d = D(value).quantize(CENT, rounding=ROUND_HALF_UP)
    if d < 0 or (d == 0 and not allow_zero):
        raise ApiError(f"{field} must be greater than 0")
    return d


def quantity(value, field="quantity"):
    d = D(value).quantize(MICRO, rounding=ROUND_HALF_UP)
    if d <= 0:
        raise ApiError(f"{field} must be greater than 0")
    return d


def parse_amount_text(text):
    """Parse money typed by people: 'Rp 1.500.000', '1,500,000.50', '(250.000)', '-12,5'."""
    raw = str(text).strip()
    s = re.sub(r"[^\d,.\-()]", "", raw)
    negative = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.replace("-", "").replace("(", "").replace(")", "")
    if not s or not re.search(r"\d", s):
        raise ApiError(f"'{raw}' is not a valid amount")
    if "," in s and "." in s:
        decimal_sep = "," if s.rfind(",") > s.rfind(".") else "."
        thousand_sep = "." if decimal_sep == "," else ","
        s = s.replace(thousand_sep, "").replace(decimal_sep, ".")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        if len(parts) > 2 or len(parts[-1]) == 3:  # 1.500.000 or 1.500 -> thousands separator
            s = "".join(parts)
        else:  # 12,5 or 12.50 -> decimal separator
            s = parts[0] + "." + parts[1]
    try:
        value = Decimal(s)
    except InvalidOperation:
        raise ApiError(f"'{raw}' is not a valid amount")
    return -value if negative else value


# ---------------------------------------------------------------- dates
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y")


def parse_date(value, field="date"):
    """Accepts date/datetime, 'YYYY-MM-DD', or day-first text such as '31/12/2026'."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None or str(value).strip() == "":
        raise ApiError(f"{field} is required")
    text = str(value).strip().split("T")[0].split(" ")[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ApiError(f"'{value}' is not a valid date (use YYYY-MM-DD)")


def last_day(year, month):
    return calendar.monthrange(year, month)[1]


def add_months(year, month, n):
    """(year, month) shifted by n months (n may be negative)."""
    index = year * 12 + (month - 1) + n
    return index // 12, index % 12 + 1


def month_bounds(year, month):
    """(first day of the month, first day of the next month)."""
    ny, nm = add_months(year, month, 1)
    return date(year, month, 1), date(ny, nm, 1)


def year_month_from(args, today=None):
    """Read ?year=&month= from a dict-like, defaulting to the current month."""
    today = today or date.today()
    try:
        year = int(args.get("year") or today.year)
        month = int(args.get("month") or today.month)
    except (TypeError, ValueError):
        raise ApiError("year and month must be numbers")
    if not 1 <= month <= 12 or not 1900 <= year <= 2200:
        raise ApiError("year or month is out of range")
    return year, month


def date_range_from(args, today=None):
    """Read ?start=&end= (inclusive, YYYY-MM-DD). Returns (first, next_day_after_end) or None if neither is given.
    Only one of them given -> the other defaults to the start of that month / today."""
    today = today or date.today()
    s_raw, e_raw = (args.get("start") or "").strip(), (args.get("end") or "").strip()
    if not s_raw and not e_raw:
        return None
    start = parse_date(s_raw, "start") if s_raw else date(parse_date(e_raw, "end").year, parse_date(e_raw, "end").month, 1)
    end = parse_date(e_raw, "end") if e_raw else today
    if end < start:
        raise ApiError("The end date is before the start date")
    if (end - start).days > 366 * 10:
        raise ApiError("The date range is too long (max 10 years)")
    return start, end + timedelta(days=1)


def is_whole_month(first, nxt):
    return first.day == 1 and nxt.day == 1 and add_months(first.year, first.month, 1) == (nxt.year, nxt.month)


def previous_span(first, nxt):
    """The period just before (first, nxt): the previous calendar month for a whole month, else the same length."""
    if is_whole_month(first, nxt):
        py, pm = add_months(first.year, first.month, -1)
        return month_bounds(py, pm)
    length = nxt - first
    return first - length, first


# ------------------------------------------------- recurring (fixed) schedule math
def occurrence_date(year, month, day):
    """The given day of a month, clamped (31 -> 28/29/30 in short months)."""
    day = min(max(int(day or 1), 1), last_day(year, month))
    return date(year, month, day)


def first_due(frequency, day, month_of_year, from_date):
    """First due date on or after from_date."""
    if frequency == "monthly":
        candidate = occurrence_date(from_date.year, from_date.month, day)
        if candidate < from_date:
            y, m = add_months(from_date.year, from_date.month, 1)
            candidate = occurrence_date(y, m, day)
        return candidate
    moy = int(month_of_year or from_date.month)
    candidate = occurrence_date(from_date.year, moy, day)
    if candidate < from_date:
        candidate = occurrence_date(from_date.year + 1, moy, day)
    return candidate


def next_due(frequency, day, month_of_year, current):
    """Due date that follows `current` (no drift: always recomputed from the rule's day)."""
    if frequency == "monthly":
        y, m = add_months(current.year, current.month, 1)
        return occurrence_date(y, m, day)
    moy = int(month_of_year or current.month)
    return occurrence_date(current.year + 1, moy, day)
