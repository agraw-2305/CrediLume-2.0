from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class FarmerFinancials:
    seasonal_income: float
    annual_income: float
    emi_monthly: float
    seasonal_emi_per_harvest: float
    total_repayment: float
    net_disposable_income: float
    recommended_safe_loan_limit: float


def _safe_float(value: object, default: float = 0.0) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:  # NaN
        return default
    return v


def compute_emi(principal: float, months: float, apr: float) -> Optional[tuple[float, float, float]]:
    principal = _safe_float(principal)
    months = _safe_float(months)
    apr = _safe_float(apr)

    if principal <= 0 or months <= 0 or apr < 0:
        return None

    n = int(round(months))
    if n <= 0:
        return None

    r = (apr / 100.0) / 12.0
    if r == 0:
        payment = principal / n
    else:
        pow_ = (1 + r) ** n
        payment = principal * (r * pow_) / (pow_ - 1)

    total_cost = payment * n
    total_interest = max(0.0, total_cost - principal)
    return float(payment), float(total_interest), float(total_cost)


def compute_farmer_financials(payload: dict[str, object]) -> FarmerFinancials:
    """Core financial engine for Farmer Mode (always runs)."""

    land_size = _safe_float(payload.get("land_size_acres") or payload.get("land_size"))
    yield_per_acre = _safe_float(payload.get("yield_per_acre"))
    price_per_quintal = _safe_float(payload.get("market_price_per_quintal") or payload.get("market_price"))
    harvests_per_year = max(1.0, _safe_float(payload.get("harvests_per_year") or 1.0))

    seasonal_income = land_size * yield_per_acre * price_per_quintal
    annual_income = seasonal_income * harvests_per_year

    loan_amount = _safe_float(payload.get("loan_amount"))
    interest_rate = _safe_float(payload.get("interest_rate"), 10.0)
    tenure_months = max(1.0, _safe_float(payload.get("tenure_months") or payload.get("loan_term_months") or payload.get("loan_term") or 24.0))

    emi_tuple = compute_emi(loan_amount, tenure_months, interest_rate)
    emi_monthly = emi_tuple[0] if emi_tuple is not None else 0.0
    total_repayment = emi_tuple[2] if emi_tuple is not None else 0.0

    seasonal_emi_per_harvest = (emi_monthly * 12.0) / harvests_per_year if harvests_per_year > 0 else emi_monthly * 12.0

    seasonal_expense = _safe_float(payload.get("seasonal_expense_estimate") or payload.get("seasonal_expense"))
    existing_debt = _safe_float(payload.get("existing_debt"))

    net_disposable_income = annual_income - (seasonal_expense * harvests_per_year) - existing_debt

    # Soft, conservative safe limit: ~30% of annual income minus existing debt.
    recommended_safe_loan_limit = max(0.0, (annual_income * 0.30) - existing_debt)

    return FarmerFinancials(
        seasonal_income=float(seasonal_income),
        annual_income=float(annual_income),
        emi_monthly=float(emi_monthly),
        seasonal_emi_per_harvest=float(seasonal_emi_per_harvest),
        total_repayment=float(total_repayment),
        net_disposable_income=float(net_disposable_income),
        recommended_safe_loan_limit=float(recommended_safe_loan_limit),
    )

