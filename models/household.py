"""One-salary household resilience model (the "Breathing Room" tab).

A cost-to-income ratio can look fine while a household is one retrenchment away
from trouble. This model asks the other question: take one salary away, keep
every commitment, and count how many months the savings last — with the car and
without it.

Pure functions, no Streamlit. Employees aged 55 and below, private sector.

Sources
  CPF rates and allocation, 2026 and 2027 (unchanged for 55 and below): CPF Board.
    Employee 20% of wage, Ordinary Wage ceiling $8,000. The OA shares below are
    the CPF Board allocation ratios (0.6217 / 0.5677 / 0.5136 / 0.4055) x 37%.
  Re-entry rates after retrenchment, 3Q 2026: MOM Labour Market Report, 21 Dec 2026.
  Everyday spending default: DOS Household Expenditure Survey 2023 averages —
    food $1,422 + information & communication $270 + clothing $120 = $1,812.

Not modelled: income tax, graduated CPF rates at very low wages, bonuses,
investment returns, and the SkillsFuture Jobseeker Support payout.
"""

from __future__ import annotations

from typing import Literal, TypedDict

EMPLOYEE_CPF_RATE = 0.20
CPF_WAGE_CEILING = 8_000
OA_RATE_BY_AGE: dict[str, float] = {
    "35 and below": 0.23,
    "Above 35 to 45": 0.21,
    "Above 45 to 50": 0.19,
    "Above 50 to 55": 0.15,
}

REENTRY_6M = 0.581
REENTRY_12M = 0.735
REENTRY_PERIOD = "3Q 2026"

HORIZON_MONTHS = 60

# Runway cut-offs. A judgement call, anchored to the two horizons MOM reports:
# under 6 months, about 4 in 10 retrenched residents would still be out of work.
RUNWAY_FRAGILE = 6
RUNWAY_SOLID = 12

LostSalary = Literal["Salary 1", "Salary 2", "Both"]


class Household(TypedDict):
    salary_1: float          # gross monthly, excluding employer CPF
    salary_2: float
    age_band: str            # key of OA_RATE_BY_AGE
    mortgage: float
    mortgage_from_cpf: bool  # pay the mortgage from CPF OA first
    parents: float
    childcare: float
    insurance: float
    living: float            # food and other everyday spending
    savings: float           # cash, after any car downpayment
    oa_balance: float


def take_home(gross: float) -> float:
    """Monthly pay after the employee's CPF share (before income tax)."""
    return gross - EMPLOYEE_CPF_RATE * min(gross, CPF_WAGE_CEILING)


def oa_inflow(gross: float, age_band: str) -> float:
    return OA_RATE_BY_AGE[age_band] * min(gross, CPF_WAGE_CEILING)


def remaining_salaries(hh: Household, lost: LostSalary | None) -> list[float]:
    s1 = 0.0 if lost in ("Salary 1", "Both") else hh["salary_1"]
    s2 = 0.0 if lost in ("Salary 2", "Both") else hh["salary_2"]
    return [s1, s2]


def monthly_position(hh: Household, car_cost: float, lost: LostSalary | None = None) -> dict:
    """Steady-state month: cash in, cash out, what is left.

    Uses only that month's OA contributions for the mortgage, not the OA balance.
    """
    salaries = remaining_salaries(hh, lost)
    cash_in = sum(take_home(s) for s in salaries)
    oa_in = sum(oa_inflow(s, hh["age_band"]) for s in salaries)
    oa_used = min(oa_in, hh["mortgage"]) if hh["mortgage_from_cpf"] else 0.0
    mortgage_cash = hh["mortgage"] - oa_used
    other = hh["parents"] + hh["childcare"] + hh["insurance"] + hh["living"]
    return {
        "cash_in": cash_in,
        "mortgage_cpf": oa_used,
        "mortgage_cash": mortgage_cash,
        "other": other,
        "car": car_cost,
        "left": cash_in - mortgage_cash - other - car_cost,
    }


def savings_path(
    hh: Household, car_cost: float, lost: LostSalary, months: int = HORIZON_MONTHS
) -> list[float]:
    """Cash savings at the end of month 0..months after the salary stops.

    The OA balance tops up the mortgage until it runs out. Values go negative
    once savings are gone, so the caller can see the size of the hole.
    """
    salaries = remaining_salaries(hh, lost)
    cash_in = sum(take_home(s) for s in salaries)
    oa_in = sum(oa_inflow(s, hh["age_band"]) for s in salaries)
    fixed = hh["parents"] + hh["childcare"] + hh["insurance"] + hh["living"] + car_cost

    cash, oa = float(hh["savings"]), float(hh["oa_balance"])
    path = [cash]
    for _ in range(months):
        oa += oa_in
        oa_used = min(oa, hh["mortgage"]) if hh["mortgage_from_cpf"] else 0.0
        oa -= oa_used
        cash += cash_in - fixed - (hh["mortgage"] - oa_used)
        path.append(cash)
    return path


def runway_months(path: list[float]) -> int | None:
    """Full months covered before cash runs out; None if it never does in range."""
    for month, cash in enumerate(path):
        if cash < 0:
            return max(month - 1, 0)
    return None


def runway_label(months: int | None) -> str:
    if months is None:
        return f"{HORIZON_MONTHS // 12}+ years"
    return f"{months} month" + ("" if months == 1 else "s")


def runway_status(months: int | None) -> Literal["Fragile", "Thin", "Solid"]:
    if months is None or months >= RUNWAY_SOLID:
        return "Solid"
    return "Fragile" if months < RUNWAY_FRAGILE else "Thin"


def max_coe_for_runway(evaluate, target_months: int, ceiling: int = 250_000) -> int | None:
    """Highest COE (to the nearest $1,000) that still leaves `target_months`.

    `evaluate(coe)` returns the runway for that COE. Runway only falls as COE
    rises, so bisect. None means even a $0 COE misses the target.
    """
    def ok(coe: int) -> bool:
        months = evaluate(coe)
        return months is None or months >= target_months

    if not ok(0):
        return None
    lo, hi = 0, ceiling // 1_000
    if ok(ceiling):
        return ceiling
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if ok(mid * 1_000) else (lo, mid)
    return lo * 1_000
