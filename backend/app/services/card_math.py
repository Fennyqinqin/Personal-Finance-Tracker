"""Credit card maths. Pure Python (no database) so it is easy to test.

Words used here:
  closing date  = the day the bank closes the statement (statement_day of each month)
  due date      = the day you must have paid that statement
  owed          = what you owe the bank (the card account balance, turned positive)
  split plan    = a purchase converted into N monthly installments (split bill)

How the estimate works
----------------------
The card account holds the FULL amount you owe, including purchases you split into installments.
For a statement that closed on date C:

    deferred(C)  = the part of your split plans the bank has NOT billed yet
    statement(C) = owed(C) - deferred(C)        (installments already billed stay inside)
    amount due   = statement(C) - payments you made after C

So splitting a purchase removes it from the statement and adds only that month's installment.
"""
from collections import namedtuple
from datetime import timedelta  # noqa: F401  (kept for callers that import it from here)
from decimal import ROUND_HALF_UP

from ..utils import CENT, ZERO, ApiError, D, add_months, occurrence_date

# purchase_date = date of the original purchase, start_date = day it was converted to installments
Plan = namedtuple("Plan", "id principal fee_total months purchase_date start_date")


# ---------------------------------------------------------------- calendar
def closing_date(year, month, statement_day):
    return occurrence_date(year, month, statement_day)  # 31 -> last day of short months


def next_closing_on_or_after(d, statement_day):
    c = closing_date(d.year, d.month, statement_day)
    if c < d:
        y, m = add_months(d.year, d.month, 1)
        c = closing_date(y, m, statement_day)
    return c


def last_closing_on_or_before(d, statement_day):
    c = closing_date(d.year, d.month, statement_day)
    if c > d:
        y, m = add_months(d.year, d.month, -1)
        c = closing_date(y, m, statement_day)
    return c


def shift_closing(c, statement_day, n):
    """Closing date n months after c (n may be negative). Recomputed from the day: no drift."""
    y, m = add_months(c.year, c.month, n)
    return closing_date(y, m, statement_day)


def due_date_for(c, statement_day, due_day):
    """Due date of the statement that closes on c (same month if the due day is later, else next month)."""
    months = 0 if due_day > statement_day else 1
    y, m = add_months(c.year, c.month, months)
    return occurrence_date(y, m, due_day)


def statement_for_month(today, statement_day, due_day):
    """Closing date of the statement whose DUE DATE falls in today's month."""
    if due_day > statement_day:
        return closing_date(today.year, today.month, statement_day)
    y, m = add_months(today.year, today.month, -1)
    return closing_date(y, m, statement_day)


# ---------------------------------------------------------------- split plans
def compute_fee(principal, months, interest_percent=ZERO, admin_fee=ZERO, monthly_amount=None):
    """Total interest + fees of a plan.

    Either the bank quoted a monthly amount (fee = monthly x months - principal),
    or we use flat interest: principal x percent per month x months + one-time admin fee.
    """
    principal = D(principal)
    if monthly_amount is not None:
        fee = D(monthly_amount) * int(months) - principal
        if fee < 0:
            raise ApiError("The monthly amount x months is less than the amount you split")
    else:
        fee = principal * D(interest_percent) / 100 * int(months) + D(admin_fee)
    return fee.quantize(CENT, rounding=ROUND_HALF_UP)


def installment_amounts(total, months):
    """Equal installments; the last one absorbs the rounding difference."""
    total = D(total)
    months = int(months)
    base = (total / months).quantize(CENT, rounding=ROUND_HALF_UP)
    return [base] * (months - 1) + [total - base * (months - 1)]


def schedule(plan, statement_day):
    """[(k, closing_date, amount)]: installment k is billed on that statement.

    The first installment goes on the first statement that closes on/after the day of conversion.
    """
    total = D(plan.principal) + D(plan.fee_total)
    first = next_closing_on_or_after(plan.start_date, statement_day)
    return [
        (k + 1, shift_closing(first, statement_day, k), amount)
        for k, amount in enumerate(installment_amounts(total, plan.months))
    ]


def deferred_at(plans, closing, statement_day):
    """Part of the split plans that was inside `owed` at that closing but is not billed yet."""
    total = ZERO
    for p in plans:
        in_balance = ZERO
        if p.purchase_date <= closing:
            in_balance += D(p.principal)
        if p.start_date <= closing:
            in_balance += D(p.fee_total)
        billed = sum((a for _, c, a in schedule(p, statement_day) if c <= closing), ZERO)
        total += max(ZERO, in_balance - billed)
    return total


def installments_in(plans, closing, statement_day):
    """Installments that appear on the statement closing on that date."""
    total = ZERO
    for p in plans:
        total += sum((a for _, c, a in schedule(p, statement_day) if c == closing), ZERO)
    return total


def statement_amount(owed_at_closing, plans, closing, statement_day, credits_after=ZERO):
    """Numbers of one statement. credits_after = payments/refunds made after the closing date."""
    billed = max(ZERO, D(owed_at_closing) - deferred_at(plans, closing, statement_day))
    inst = min(installments_in(plans, closing, statement_day), billed)
    paid = D(credits_after)
    return {
        "billed": billed,
        "installments": inst,
        "other": billed - inst,
        "paid": paid,
        "due": max(ZERO, billed - paid),
    }


def minimum_payment(due, percent):
    return (D(due) * D(percent) / 100).quantize(CENT, rounding=ROUND_HALF_UP)
