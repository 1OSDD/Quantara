"""Personal-finance calculators for education (compound growth, savings goals, loans, debt payoff,
emergency fund, inflation). Pure; no I/O.

Every input (rates, amounts, horizons) is supplied by the user or stated as an assumption in the
conversation; the results are hypothetical worked examples, never market data or forecasts.
Monthly compounding throughout; contributions and payments at the end of each month.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

Calc = Literal[
    "compound_growth",
    "savings_goal",
    "loan_payment",
    "debt_payoff",
    "emergency_fund",
    "inflation",
    "rule_of_72",
]
MAX_MONTHS = 1200  # 100 years


class CalcError(ValueError):
    pass


@dataclass(frozen=True)
class CalcResult:
    calc: str
    inputs: dict[str, float]
    results: dict[str, float]
    # (year, value) points for a chart; empty when not meaningful
    path: list[tuple[int, float]] = field(default_factory=list)
    path_label: str = ""
    notes: list[str] = field(default_factory=list)


def _months(years: float) -> int:
    n = round(years * 12)
    if n <= 0 or n > MAX_MONTHS:
        raise CalcError("The horizon must be between one month and 100 years.")
    return n


def _rate(annual: float) -> float:
    if annual <= -1 or annual > 1:
        raise CalcError("Rates are decimals between -100% and 100% a year (e.g. 0.05 for 5%).")
    return annual / 12


def compound_growth(
    principal: float, monthly: float, annual_rate: float, years: float
) -> CalcResult:
    if principal < 0 or monthly < 0:
        raise CalcError("Amounts cannot be negative.")
    n, r = _months(years), _rate(annual_rate)
    bal = principal
    path = [(0, round(principal, 2))]
    for m in range(1, n + 1):
        bal = bal * (1 + r) + monthly
        if m % 12 == 0 or m == n:
            path.append((math.ceil(m / 12), round(bal, 2)))
    contributed = principal + monthly * n
    return CalcResult(
        "compound_growth",
        {"principal": principal, "monthly": monthly, "annual_rate": annual_rate, "years": years},
        {
            "final_balance": round(bal, 2),
            "total_contributed": round(contributed, 2),
            "growth": round(bal - contributed, 2),
        },
        path,
        "Balance at the end of each year",
    )


def savings_goal(
    target: float, years: float, annual_rate: float, principal: float = 0.0
) -> CalcResult:
    if target <= 0 or principal < 0:
        raise CalcError("The target must be positive and the starting amount not negative.")
    n, r = _months(years), _rate(annual_rate)
    grown = principal * (1 + r) ** n
    if grown >= target:
        monthly = 0.0
    elif r == 0:
        monthly = (target - grown) / n
    else:
        monthly = (target - grown) * r / ((1 + r) ** n - 1)
    return CalcResult(
        "savings_goal",
        {"target": target, "years": years, "annual_rate": annual_rate, "principal": principal},
        {"monthly_saving": round(monthly, 2), "total_saved": round(principal + monthly * n, 2)},
    )


def loan_payment(principal: float, annual_rate: float, years: float) -> CalcResult:
    if principal <= 0:
        raise CalcError("The loan amount must be positive.")
    n, r = _months(years), _rate(annual_rate)
    pay = principal / n if r == 0 else principal * r / (1 - (1 + r) ** -n)
    bal = principal
    path = [(0, round(bal, 2))]
    for m in range(1, n + 1):
        bal = bal * (1 + r) - pay
        if m % 12 == 0 or m == n:
            path.append((math.ceil(m / 12), round(max(bal, 0.0), 2)))
    return CalcResult(
        "loan_payment",
        {"principal": principal, "annual_rate": annual_rate, "years": years},
        {
            "monthly_payment": round(pay, 2),
            "total_paid": round(pay * n, 2),
            "total_interest": round(pay * n - principal, 2),
        },
        path,
        "Amount still owed at the end of each year",
    )


def debt_payoff(balance: float, annual_rate: float, monthly_payment: float) -> CalcResult:
    if balance <= 0 or monthly_payment <= 0:
        raise CalcError("The balance and the monthly payment must be positive.")
    r = _rate(annual_rate)
    if monthly_payment <= balance * r:
        raise CalcError("This payment does not cover the monthly interest, so the debt would grow.")
    bal, months, interest = balance, 0, 0.0
    path = [(0, round(bal, 2))]
    while bal > 1e-9 and months < MAX_MONTHS:
        i = bal * r
        interest += i
        bal = bal + i - monthly_payment
        months += 1
        if months % 12 == 0 or bal <= 1e-9:
            path.append((math.ceil(months / 12), round(max(bal, 0.0), 2)))
    return CalcResult(
        "debt_payoff",
        {"balance": balance, "annual_rate": annual_rate, "monthly_payment": monthly_payment},
        {"months": float(months), "total_interest": round(interest, 2)},
        path,
        "Debt left at the end of each year",
    )


def emergency_fund(
    monthly_expenses: float, months_low: float = 3, months_high: float = 6
) -> CalcResult:
    if monthly_expenses <= 0 or not 0 < months_low <= months_high <= 24:
        raise CalcError("Expenses must be positive and the months between 0 and 24.")
    return CalcResult(
        "emergency_fund",
        {
            "monthly_expenses": monthly_expenses,
            "months_low": months_low,
            "months_high": months_high,
        },
        {
            "target_low": round(monthly_expenses * months_low, 2),
            "target_high": round(monthly_expenses * months_high, 2),
        },
        notes=["3 to 6 months of expenses is a common rule of thumb, not a requirement."],
    )


def inflation(amount: float, annual_inflation: float, years: float) -> CalcResult:
    if amount <= 0:
        raise CalcError("The amount must be positive.")
    _months(years)
    if annual_inflation <= -1 or annual_inflation > 1:
        raise CalcError("Inflation is a decimal between -100% and 100% a year.")
    factor = (1 + annual_inflation) ** years
    path = [
        (y, round(amount / (1 + annual_inflation) ** y, 2)) for y in range(math.ceil(years) + 1)
    ]
    return CalcResult(
        "inflation",
        {"amount": amount, "annual_inflation": annual_inflation, "years": years},
        {
            "buying_power_today": round(amount / factor, 2),
            "future_cost_of_same_basket": round(amount * factor, 2),
        },
        path,
        "What the amount buys, in today's money",
    )


def rule_of_72(annual_rate: float) -> CalcResult:
    if annual_rate <= 0 or annual_rate > 1:
        raise CalcError("The rate must be a positive decimal (e.g. 0.06 for 6%).")
    exact = math.log(2) / math.log(1 + annual_rate)
    return CalcResult(
        "rule_of_72",
        {"annual_rate": annual_rate},
        {"years_rule_of_72": round(0.72 / annual_rate, 2), "years_exact": round(exact, 2)},
        notes=["The rule of 72 is a shortcut; the exact figure uses yearly compounding."],
    )
