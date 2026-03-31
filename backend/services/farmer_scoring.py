from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .farmer_calculations import FarmerFinancials


RiskBand = Literal["Low", "Medium", "High"]


@dataclass
class FarmerScore:
    score: float
    risk_band: RiskBand
    approval_probability: float
    recommendation: str


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _safe_float(value: object, default: float = 0.0) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:  # NaN
        return default
    return v


def rule_based_score(
    *,
    financials: FarmerFinancials,
    payload: dict[str, object],
) -> FarmerScore:
    """Rule-based scoring fallback (always available). Returns 0–100 score + risk band."""

    # Normalized feature buckets (mirror the JS demo logic conceptually).
    irrigation = str(payload.get("irrigation_type") or "").strip().lower()
    irrigation_map = {
        "drip": 1.0,
        "irrigated": 0.9,
        "canal": 0.8,
        "rain-fed": 0.45,
        "rain fed": 0.45,
        "rainfed": 0.45,
    }
    irrigation_score = irrigation_map.get(irrigation, 0.7)

    repayment = str(payload.get("repayment_history") or "").strip().lower()
    repay_map = {"good": 1.0, "average": 0.65, "poor": 0.30}
    repayment_score = repay_map.get(repayment, 0.6)

    experience_years = _safe_float(payload.get("farming_experience_years") or payload.get("farm_experience") or 0.0)
    exp_score = _clamp(experience_years / 18.0, 0.0, 1.0)

    harvests_per_year = _safe_float(payload.get("harvests_per_year") or 1.0)
    harvests_per_year = _clamp(harvests_per_year, 1.0, 3.0)
    harvests_score = (harvests_per_year - 1.0) / 2.0  # 1→0, 2→0.5, 3→1

    soil = str(payload.get("soil_quality") or "").strip().lower()
    soil_map = {"low": 0.35, "medium": 0.70, "high": 1.0}
    soil_score = soil_map.get(soil, 0.65)

    crop = str(payload.get("crop_type") or "Wheat").strip()
    crop_risk_map = {
        "Wheat": 0.25,
        "Rice": 0.35,
        "Sugarcane": 0.30,
        "Maize": 0.40,
        "Cotton": 0.55,
        "Pulses": 0.50,
        "Mustard": 0.38,
        "Potato": 0.60,
    }
    crop_risk = crop_risk_map.get(crop, 0.40)
    crop_score = 1.0 - crop_risk  # lower volatility → higher score

    govt_scheme = bool(payload.get("govt_scheme") or payload.get("govt_scheme_beneficiary"))
    secondary_income = bool(payload.get("secondary_income") or payload.get("has_secondary_income"))

    # Debt-stress: use annual income and total leverage (existing + requested).
    annual_income = financials.annual_income
    existing_debt = _safe_float(payload.get("existing_debt") or 0.0)
    loan_amount = _safe_float(payload.get("loan_amount") or 0.0)
    total_debt = existing_debt + loan_amount
    raw_dti = total_debt / annual_income if annual_income > 0 else 10.0
    dti_score = 1.0 - _clamp((raw_dti - 0.35) / (1.2 - 0.35), 0.0, 1.0)

    # Human-readable approval probability mapping (0–1) based on composite score.
    weights = {
        "irrigation": 16.0,
        "repayment": 18.0,
        "dti": 18.0,
        "experience": 10.0,
        "harvests": 8.0,
        "soil": 10.0,
        "scheme": 6.0,
        "secondary": 6.0,
        "crop": 8.0,
    }

    score = 0.0
    score += weights["irrigation"] * irrigation_score
    score += weights["repayment"] * repayment_score
    score += weights["dti"] * dti_score
    score += weights["experience"] * exp_score
    score += weights["harvests"] * harvests_score
    score += weights["soil"] * soil_score
    score += weights["scheme"] * (1.0 if govt_scheme else 0.0)
    score += weights["secondary"] * (1.0 if secondary_income else 0.0)
    score += weights["crop"] * crop_score

    score = _clamp(score, 0.0, 100.0)

    if score >= 72.0:
        risk_band: RiskBand = "Low"
    elif score >= 45.0:
        risk_band = "Medium"
    else:
        risk_band = "High"

    # Map score to a smooth approval probability for UX / narrative.
    if risk_band == "Low":
        approval_probability = 0.78 + (score - 72.0) / 100.0 * 0.22  # approx 78–100%
    elif risk_band == "Medium":
        approval_probability = 0.50 + (score - 45.0) / 100.0 * 0.28  # approx 50–78%
    else:
        approval_probability = 0.22 + score / 100.0 * 0.27  # approx 22–49%

    approval_probability = float(_clamp(approval_probability, 0.0, 1.0))

    if risk_band == "Low":
        recommendation = "Strong eligibility profile with stable repayment capacity."
    elif risk_band == "Medium":
        recommendation = "Balanced eligibility profile; align loan size with seasonal cash flow."
    else:
        recommendation = "Emerging eligibility profile; improve outcomes with a lower initial limit and steady repayment history."

    return FarmerScore(
        score=float(score),
        risk_band=risk_band,
        approval_probability=approval_probability,
        recommendation=recommendation,
    )


def build_rule_based_insights(
    *,
    financials: FarmerFinancials,
    score: FarmerScore,
    payload: dict[str, object],
) -> dict[str, str]:
    """Plain-language insights for the rule-based engine (used as base or full fallback)."""

    irrigation = str(payload.get("irrigation_type") or "").strip()
    repayment = str(payload.get("repayment_history") or "").strip()
    crop = str(payload.get("crop_type") or "").strip()

    seasonal_income = financials.seasonal_income
    seasonal_expense = _safe_float(payload.get("seasonal_expense_estimate") or payload.get("seasonal_expense") or 0.0)
    existing_debt = _safe_float(payload.get("existing_debt") or 0.0)
    loan_amount = _safe_float(payload.get("loan_amount") or 0.0)
    harvests_per_year = _safe_float(payload.get("harvests_per_year") or 1.0)
    harvests_per_year = _clamp(harvests_per_year, 1.0, 3.0)

    seasonal_emi = financials.seasonal_emi_per_harvest
    profit_proxy = seasonal_income - seasonal_expense

    irrigation_lower = irrigation.lower()
    is_rain_fed = "rain" in irrigation_lower

    # Risk assessment
    loan_vs_season = loan_amount / seasonal_income if seasonal_income > 0 else 99.0
    expense_burden = seasonal_expense / seasonal_income if seasonal_income > 0 else 1.0

    if (not is_rain_fed) and repayment.lower() == "good" and loan_vs_season <= 1.2 and expense_burden <= 0.55:
        risk_assessment = (
            f"Strong profile: {irrigation or 'irrigated'} farming with stable yields and manageable leverage "
            "relative to seasonal income."
        )
    elif is_rain_fed or loan_vs_season > 1.8 or repayment.lower() == "average":
        risk_assessment = (
            "Balanced profile: seasonal variation due to rain-fed or variable irrigation and moderate leverage."
        )
    else:
        risk_assessment = (
            "Profile can be improved by adjusting loan size versus harvest income and improving repayment "
            "consistency over upcoming seasons."
        )

    # Crop recommendation
    crop_risk_map = {
        "Wheat": 0.25,
        "Rice": 0.35,
        "Sugarcane": 0.30,
        "Maize": 0.40,
        "Cotton": 0.55,
        "Pulses": 0.50,
        "Mustard": 0.38,
        "Potato": 0.60,
    }
    crop_risk = crop_risk_map.get(crop, 0.40)
    if profit_proxy >= seasonal_income * 0.45 and crop_risk < 0.5:
        crop_recommendation = (
            f"Maintain your current crop rotation. {crop or 'Primary crop'} profitability looks stable "
            "under current yield and price assumptions."
        )
    elif crop_risk >= 0.55:
        crop_recommendation = (
            f"Consider diversification: {crop or 'Current crop'} is relatively volatile. "
            "Add at least one lower-risk crop cycle and explore crop insurance."
        )
    else:
        crop_recommendation = (
            "Review local price trends and cost of inputs. If margins remain thin, consider shifting part of the "
            "acreage towards a more profitable but regionally proven crop."
        )

    # Repayment capacity
    if seasonal_income > 0 and seasonal_emi <= seasonal_income * 0.25:
        repayment_capacity = (
            "Repayment looks comfortable: seasonal EMI is well supported by expected harvest income."
        )
    elif seasonal_income > 0 and seasonal_emi <= seasonal_income * 0.38:
        repayment_capacity = (
            "Repayment is a stretch: consider a slightly lower loan amount or a longer tenure aligned to harvest "
            "cycles to smooth cash flows."
        )
    else:
        repayment_capacity = (
            "Repayment risk is elevated: requested EMI would absorb a large share of seasonal cash inflows. "
            "Reduce ticket size or extend tenure to avoid post-harvest stress."
        )

    # Eligibility summary
    if score.risk_band == "Low":
        eligibility_summary = "Good candidate for Agri-loan approval, subject to standard documentation."
    elif score.risk_band == "Medium":
        eligibility_summary = (
            "Eligible with a moderated limit and structured repayment monitoring."
        )
    else:
        eligibility_summary = (
            "Approval potential is stronger with a lower initial limit and a step-up repayment track record."
        )

    # Optional AI-style suggestion
    govt_scheme = bool(payload.get("govt_scheme") or payload.get("govt_scheme_beneficiary"))
    secondary_income = bool(payload.get("secondary_income") or payload.get("has_secondary_income"))
    if not govt_scheme:
        ai_suggestion = (
            "Explore Kisan credit card and eligible government subsidy schemes to lower effective cost of credit."
        )
    elif is_rain_fed:
        ai_suggestion = (
            "Consider crop insurance and micro-irrigation upgrades to stabilise yields under variable rainfall."
        )
    elif not secondary_income:
        ai_suggestion = (
            "Building a small livestock or allied-income stream can further stabilise cash flow between harvests."
        )
    else:
        ai_suggestion = (
            f"Align repayments to your {int(harvests_per_year)} harvest cycle and prepay early in strong seasons "
            "to reduce total interest outgo."
        )

    return {
        "risk_assessment": risk_assessment,
        "crop_recommendation": crop_recommendation,
        "repayment_capacity": repayment_capacity,
        "eligibility_summary": eligibility_summary,
        "ai_suggestion": ai_suggestion,
    }

