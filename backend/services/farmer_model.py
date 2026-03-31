from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Optional

import numpy as np
import pandas as pd
from joblib import load as joblib_load


_MODEL_PATH_ENV = "FARMER_MODEL_PATH"
_ENCODER_PATH_ENV = "FARMER_ENCODER_PATH"
_DEFAULT_MODEL_FILENAME = "farmer_model.pkl"
_DEFAULT_ENCODER_FILENAME = "fraud_target_encoder.pkl"

_farmer_model: Any | None = None
_farmer_model_error: str | None = None
_farmer_model_version: str = "unknown"

_target_encoder: Any | None = None
_encoder_error: str | None = None


@dataclass
class FarmerModelResult:
    approval_probability: float
    predicted_class: str
    raw_score: float


def _resolve_model_path(base_dir: str) -> str:
    env_path = (os.environ.get(_MODEL_PATH_ENV) or "").strip()
    if env_path:
        candidate = env_path if os.path.isabs(env_path) else os.path.join(base_dir, env_path)
        if os.path.exists(candidate):
            return candidate

    candidate = os.path.join(base_dir, "models", _DEFAULT_MODEL_FILENAME)
    if os.path.exists(candidate):
        return candidate

    # As a final fallback, look at project root.
    candidate_root = os.path.join(base_dir, _DEFAULT_MODEL_FILENAME)
    return candidate_root


def _load_farmer_model(base_dir: Optional[str] = None) -> Any | None:
    global _farmer_model, _farmer_model_error, _farmer_model_version

    if _farmer_model is not None:
        return _farmer_model
    if _farmer_model_error is not None:
        return None

    base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    path = _resolve_model_path(project_root)

    if not os.path.exists(path):
        _farmer_model_error = f"Farmer model not found at '{path}'."
        return None

    try:
        model = joblib_load(path)
        _farmer_model = model
        _farmer_model_version = getattr(model, "version_", "1.0.0")
        return model
    except Exception as exc:
        _farmer_model_error = f"Failed to load farmer model: {exc}"
        return None


def get_farmer_model_version() -> str:
    return _farmer_model_version


def _resolve_encoder_path(base_dir: str) -> str:
    """Resolve path to target encoder pickle file."""
    env_path = (os.environ.get(_ENCODER_PATH_ENV) or "").strip()
    if env_path:
        candidate = env_path if os.path.isabs(env_path) else os.path.join(base_dir, env_path)
        if os.path.exists(candidate):
            return candidate

    # First check project root
    candidate_root = os.path.join(base_dir, _DEFAULT_ENCODER_FILENAME)
    if os.path.exists(candidate_root):
        return candidate_root
    
    # Check models/ subdirectory
    candidate_models = os.path.join(base_dir, "models", _DEFAULT_ENCODER_FILENAME)
    if os.path.exists(candidate_models):
        return candidate_models
    
    return candidate_root


def _load_target_encoder(base_dir: Optional[str] = None) -> Any | None:
    """Load the target encoder for categorical feature encoding."""
    global _target_encoder, _encoder_error

    if _target_encoder is not None:
        return _target_encoder
    if _encoder_error is not None:
        return None

    base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    path = _resolve_encoder_path(project_root)

    if not os.path.exists(path):
        _encoder_error = f"Target encoder not found at '{path}'."
        return None

    try:
        encoder = joblib_load(path)
        _target_encoder = encoder
        return encoder
    except Exception as exc:
        _encoder_error = f"Failed to load target encoder: {exc}"
        return None


def _to_feature_frame(payload: dict[str, Any]) -> pd.DataFrame:
    """Map incoming JSON payload to model features.

    This assumes your trained model expects a flat tabular structure that can
    be constructed from the Farmer Mode inputs. Adjust the feature mapping
    below to match your actual training pipeline.
    
    Applies target encoding to categorical features if encoder is available.
    """

    land_size = float(payload.get("land_size_acres") or payload.get("land_size") or 0.0)
    harvests = float(payload.get("harvests_per_year") or 1.0)
    seasonal_income = float(payload.get("seasonal_income") or 0.0)
    annual_income = float(payload.get("annual_income") or 0.0)
    existing_debt = float(payload.get("existing_debt") or 0.0)
    loan_amount = float(payload.get("loan_amount") or 0.0)
    seasonal_expense = float(payload.get("seasonal_expense_estimate") or payload.get("seasonal_expense") or 0.0)

    total_debt = existing_debt + loan_amount
    annual_dti = total_debt / annual_income if annual_income > 0 else np.nan

    # Get categorical values with defaults
    irrigation_type = payload.get("irrigation_type") or "rain-fed"
    crop_type = payload.get("crop_type") or "Wheat"
    soil_quality = payload.get("soil_quality") or "medium"
    repayment_history = payload.get("repayment_history") or "average"

    # Try to apply target encoding if encoder is available
    encoder = _load_target_encoder()
    
    if encoder is not None:
        try:
            # Apply encoding to categorical features
            # The encoder likely has methods like transform() or columns for each category
            irrigation_encoded = encoder.transform([[irrigation_type]])[0][0] if hasattr(encoder, 'transform') else irrigation_type
            crop_encoded = encoder.transform([[crop_type]])[0][0] if hasattr(encoder, 'transform') else crop_type
            soil_encoded = encoder.transform([[soil_quality]])[0][0] if hasattr(encoder, 'transform') else soil_quality
            repay_encoded = encoder.transform([[repayment_history]])[0][0] if hasattr(encoder, 'transform') else repayment_history
        except Exception:
            # Fallback to raw categorical values if encoding fails
            irrigation_encoded = irrigation_type
            crop_encoded = crop_type
            soil_encoded = soil_quality
            repay_encoded = repayment_history
    else:
        # No encoder available, use raw values
        irrigation_encoded = irrigation_type
        crop_encoded = crop_type
        soil_encoded = soil_quality
        repay_encoded = repayment_history

    features = {
        "land_size_acres": land_size,
        "harvests_per_year": harvests,
        "seasonal_income": seasonal_income,
        "annual_income": annual_income,
        "existing_debt": existing_debt,
        "requested_amount": loan_amount,
        "seasonal_expense": seasonal_expense,
        "annual_dti": annual_dti,
        "irrigation_type": irrigation_encoded,
        "crop_type": crop_encoded,
        "soil_quality": soil_encoded,
        "repayment_history": repay_encoded,
        "govt_scheme": bool(payload.get("govt_scheme") or payload.get("govt_scheme_beneficiary")),
        "secondary_income": bool(payload.get("secondary_income") or payload.get("has_secondary_income")),
        "farming_experience_years": float(payload.get("farming_experience_years") or payload.get("farm_experience") or 0.0),
    }

    df = pd.DataFrame([features])
    return df


def predict_with_farmer_model(payload: dict[str, Any]) -> tuple[Optional[FarmerModelResult], Optional[str]]:
    """Best-effort ML prediction.

    Returns (result, error). If model is unavailable or fails, result is None and
    error contains a human-readable message.
    """

    model = _load_farmer_model()
    if model is None:
        return None, _farmer_model_error or "Farmer model not available."

    try:
        X = _to_feature_frame(payload)
        y_pred = model.predict(X)
        try:
            # Prefer calibrated probabilities when available.
            proba = model.predict_proba(X)
        except Exception:
            proba = None

        approval_probability: float
        predicted_class: str

        if proba is not None and proba.shape[1] >= 2:
            # Assume positive/outcome class is index 1.
            approval_probability = float(proba[0, 1])
        else:
            # Map predicted label to pseudo-probability as a coarse fallback.
            raw = y_pred[0]
            if str(raw).lower() in {"approve", "approved", "good"}:
                approval_probability = 0.7
            elif str(raw).lower() in {"reject", "rejected", "bad"}:
                approval_probability = 0.2
            else:
                approval_probability = 0.5

        predicted_class = str(y_pred[0])

        result = FarmerModelResult(
            approval_probability=max(0.0, min(1.0, approval_probability)),
            predicted_class=predicted_class,
            raw_score=approval_probability,
        )
        return result, None
    except Exception as exc:
        return None, f"Farmer model prediction failed: {exc}"

