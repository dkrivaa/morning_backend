import calendar
from datetime import datetime

from models.models import ReportPeriod

"""
report_period.py
-------------------
Utility for determining the bimonthly reporting period used by official tax authorities.

Periods (Israeli VAT bimonthly cycle):
  Jan/Feb  Mar/Apr  May/Jun  Jul/Aug  Sep/Oct  Nov/Dec

Default-period rule:
  - If today falls within the first GRACE_DAYS days of a new period
    → return the PREVIOUS period.
  - Otherwise → return the CURRENT period.
  - Year-boundary: Jan 1-5 → Nov/Dec of the PREVIOUS year.

Primary output  →  GreenInvoiceDateRange
  .fromDate  str  "YYYY-MM-DD"   ready to drop into any GreenInvoice payload
  .toDate    str  "YYYY-MM-DD"   ready to drop into any GreenInvoice payload
"""

# ── Constants ────────────────────────────────────────────────────────────────
GRACE_DAYS = 5  # Number of days at the start of a period to trigger previous-period logic

# Six bimonthly periods: (start_month, end_month)
_PERIODS: list[tuple[int, int]] = [
    (1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12)
]


# ── Helpers ──────────────────────────────────────────────────────────────────
def _last_day_of_month(year: int, month: int) -> int:
    """ Return the last day of a given month and year. """
    return calendar.monthrange(year, month)[1]


def _build(year: int, period_index: int) -> ReportPeriod:
    sm, em = _PERIODS[period_index]
    last = _last_day_of_month(year, em)
    return ReportPeriod(
        fromDate=f"{year:04d}-{sm:02d}-01",
        toDate=f"{year:04d}-{em:02d}-{last:02d}",
        )


def _previous(year: int, index: int) -> ReportPeriod:
    if index == 0:
        return _build(year - 1, 5)  # Nov/Dec of prior year
    return _build(year, index - 1)


# ── Public API ───────────────────────────────────────────────────────────────
def report_period(date: str = None) -> ReportPeriod:
    """ Determine the reporting period for a given date string "YYYY-MM-DD". """
    if date:
        year, month, _ = map(int, date.split('-'))
        return _build(year, (month - 1) // 2)

    today = datetime.today()
    year, month, day = today.year, today.month, today.day
    period_index = (month - 1) // 2

    # Grace only if today is within GRACE_DAYS of the start of a NEW period
    in_grace = month == _PERIODS[period_index][0] and day <= GRACE_DAYS
    if in_grace:
        return _previous(year, period_index)

    return _build(year, period_index)

