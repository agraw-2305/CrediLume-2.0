from __future__ import annotations

from typing import Any, Dict

from flask import Blueprint, jsonify, request

from services.farmer_calculations import compute_farmer_financials
from services.farmer_model import get_farmer_model_version, predict_with_farmer_model
from services.farmer_scoring import build_rule_based_insights, rule_based_score
from services.agri_ai import call_agri_ai


farmer_bp = Blueprint("farmer_api", __name__)

_NO_AI_FALLBACK_TEXT = (
    "Explore Kisan credit card and eligible government subsidy schemes to lower effective cost of credit."
)

def _json_payload() -> Dict[str, Any]:
    if request.is_json:
        data = request.get_json(silent=True) or {}
    else:
        data = request.form.to_dict()
    return dict(data or {})


@farmer_bp.route("/evaluate", methods=["POST"])
def evaluate_farmer() -> Any:
    """Hybrid backend for Farmer Mode / Agri-Loan.

    Priority:
    1) Always run deterministic financials + rule-based score.
    2) Try AI for enhanced narrative (does not change numbers).
    3) If AI unavailable, try ML model for approval_probability.
    4) If ML also unavailable, stick to rule-based scoring.
    """

    try:
        raw = _json_payload()

        # Normalize a few key names so services can reuse them easily.
        normalized: Dict[str, Any] = {
            "farmer_name": raw.get("farmer_name"),
            "age": raw.get("farmer_age") or raw.get("age"),
            "land_size_acres": raw.get("land_size") or raw.get("land_size_acres"),
            "crop_type": raw.get("crop_type"),
            "irrigation_type": raw.get("irrigation_type"),
            "harvests_per_year": raw.get("harvests_per_year"),
            "yield_per_acre": raw.get("yield_per_acre"),
            "market_price_per_quintal": raw.get("market_price") or raw.get("market_price_per_quintal"),
            "farming_experience_years": raw.get("farm_experience") or raw.get("farming_experience_years"),
            "district": raw.get("district") or raw.get("location") or raw.get("location_district"),
            "soil_quality": raw.get("soil_quality"),
            "repayment_history": raw.get("repayment_history"),
            "govt_scheme_beneficiary": raw.get("govt_scheme") or raw.get("kisan_card_beneficiary"),
            "has_secondary_income": raw.get("secondary_income") or raw.get("has_secondary_income"),
            "seasonal_expense_estimate": raw.get("seasonal_expense") or raw.get("seasonal_expense_estimate"),
            "existing_debt": raw.get("existing_debt"),
            "loan_amount": raw.get("loan_amount"),
            "interest_rate": raw.get("interest_rate"),
            "tenure_months": raw.get("tenure_months") or raw.get("loan_term"),
            "loan_purpose": raw.get("purpose") or raw.get("purpose_of_loan"),
        }

        # 1) Always-on financial engine.
        financials = compute_farmer_financials(normalized)

        # 2) Rule-based scoring (always available).
        rb_score = rule_based_score(financials=financials, payload=normalized)
        rb_insights = build_rule_based_insights(financials=financials, score=rb_score, payload=normalized)

        # Build base structures for the response.
        financials_out = {
            "seasonal_income": financials.seasonal_income,
            "annual_income": financials.annual_income,
            "emi_monthly": financials.emi_monthly,
            "seasonal_emi_per_harvest": financials.seasonal_emi_per_harvest,
            "total_repayment": financials.total_repayment,
            "net_disposable_income": financials.net_disposable_income,
            "recommended_safe_loan_limit": financials.recommended_safe_loan_limit,
        }

        scoring_out = {
            "credit_score": rb_score.score,
            "risk_band": rb_score.risk_band,
            "approval_probability": rb_score.approval_probability,
            "recommendation": rb_score.recommendation,
        }

        insights_out: Dict[str, str] = dict(rb_insights)

        ai_used = False
        ml_used = False
        rule_used = True
        engine_used = "rule-based"

        # 3) Optional AI explanation layer (does not override numeric scoring).
        ai_result = call_agri_ai(financials=financials_out, scoring=scoring_out)
        ai_text = (ai_result or {}).get("ai_suggestion", "").strip() if ai_result else ""
        if ai_result and ai_text:
            ai_used = True
            # Only overwrite the "ai_suggestion" field; keep rule explanations for the other slots.
            insights_out["ai_suggestion"] = ai_text
            engine_used = "ai-enhanced"
        else:
            # If no AI provider works, always show the required fallback text in the Optional AI Suggestion box.
            insights_out["ai_suggestion"] = _NO_AI_FALLBACK_TEXT

        # 4) ML model fallback for approval_probability when AI is unavailable.
        ml_version = get_farmer_model_version()
        ml_error: str | None = None
        if not ai_used:
            enriched_payload = dict(normalized)
            enriched_payload.update(
                {
                    "seasonal_income": financials.seasonal_income,
                    "annual_income": financials.annual_income,
                }
            )
            ml_result, ml_error = predict_with_farmer_model(enriched_payload)
            if ml_result is not None:
                ml_used = True
                engine_used = "ml-fallback"
                rb_prob = float(scoring_out["approval_probability"])
                ml_prob = float(ml_result.approval_probability)
                blended_prob = (0.7 * rb_prob) + (0.3 * ml_prob)
                scoring_out["approval_probability"] = max(0.0, min(1.0, blended_prob))
            else:
                engine_used = "rule-based"

        meta_out = {
            "ai_used": ai_used,
            "ml_fallback_used": ml_used,
            "rule_based_used": rule_used,
            "model_version": ml_version,
            "ml_error": ml_error,
            "engine_used": engine_used,
        }

        return jsonify(
            {
                "ok": True,
                "financials": financials_out,
                "scoring": scoring_out,
                "insights": insights_out,
                "meta": meta_out,
            }
        )
    except Exception as exc:  # pragma: no cover - defensive
        return jsonify({"ok": False, "error": str(exc)}), 400

