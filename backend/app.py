import warnings
warnings.filterwarnings("ignore")

import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from typing import Any

from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request
from joblib import load as joblib_load

try:
    from pydantic import BaseModel, Field, ValidationError, field_validator
except Exception:
    BaseModel = None
    Field = None
    ValidationError = None
    field_validator = None

try:
    import google.generativeai as genai
except Exception:
    genai = None

try:
    shap = importlib.import_module("shap")
except Exception:
    shap = None

try:
    from groq import Groq
except Exception:
    Groq = None


def _load_local_env(env_path: str = ".env"):
    """Load simple KEY=VALUE pairs from a local .env file if present."""
    if not os.path.exists(env_path):
        return

    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue

                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")

                if key and key not in os.environ:
                    os.environ[key] = value
    except Exception:
        # App should still run even if .env parsing fails.
        pass


_load_local_env()


GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GROQ_API_KEY = (os.environ.get("GROQ_API_KEY") or os.environ.get("AGRI_AI_API_KEY") or "")
GROQ_MODEL = (os.environ.get("GROQ_MODEL") or os.environ.get("AGRI_AI_MODEL") or "llama-3.3-70b-versatile")

# Lazy-load Groq and Gemini clients (don't initialize at startup; too slow on Render)
_groq_client = None
_gemini_configured = False


def _get_groq_client():
    """Lazily initialize Groq client on first use (avoid startup hang)."""
    global _groq_client
    if _groq_client is not None:
        return _groq_client

    if not GROQ_API_KEY or Groq is None:
        return None

    if Groq is not None and GROQ_API_KEY:
        try:
            _groq_client = Groq(api_key=GROQ_API_KEY)
        except Exception as e:
            print(f"[WARNING] Failed to initialize Groq client: {e}", flush=True)
            _groq_client = None
    return _groq_client


def _ensure_gemini_configured():
    """Lazily configure Gemini on first use (avoid startup hang)."""
    global _gemini_configured
    if _gemini_configured:
        return
    _gemini_configured = True
    if genai is not None and GEMINI_API_KEY and hasattr(genai, "configure"):
        try:
            getattr(genai, "configure")(api_key=GEMINI_API_KEY)
        except Exception as e:
            print(f"[WARNING] Failed to configure Gemini: {e}", flush=True)


# ═════════════════════════════════════════════════════════════════════════════
# PYDANTIC MODELS FOR STRUCTURED CHAT RESPONSES
# ═════════════════════════════════════════════════════════════════════════════
LoanAdvice = None  # type: ignore[assignment]
if BaseModel is not None and Field is not None:
    class LoanAdvice(BaseModel):  # type: ignore[no-redef]
        """Structured loan advice response."""
        snapshot: str = Field(..., description="Summary of current loan situation")
        why_this_result: str = Field(..., description="Explanation of loan assessment")
        best_moves_now: list[str] = Field(default_factory=list, description="Top 3-5 actionable steps")
        action_plan_30_60_90: dict[str, list[str]] = Field(
            default_factory=lambda: {"30_days": [], "60_days": [], "90_days": []},
            description="Timeline-based action plan"
        )
        risk_watchouts: list[str] = Field(default_factory=list, description="Key risks to monitor")
        approval_confidence: str = Field(default="moderate", description="Approval likelihood: low/moderate/high")
        
        class Config:
            str_strip_whitespace = True
            json_schema_extra = {
                "example": {
                    "snapshot": "₹10L loan, 10yr tenure, 10% rate, ₹10.6K EMI",
                    "why_this_result": "Good affordability at 8% DTI, strong credit score",
                    "best_moves_now": ["Reduce existing EMI", "Increase income documentation"],
                    "action_plan_30_60_90": {
                        "30_days": ["Gather documents"],
                        "60_days": ["Submit application"],
                        "90_days": ["Follow up on approval"]
                    },
                    "risk_watchouts": ["Market rate hikes", "Job stability"],
                    "approval_confidence": "high"
                }
            }

app = Flask(__name__, template_folder='../frontend/templates', static_folder='../frontend/static')

# Register modular blueprints
try:
    from routes.farmer_api import farmer_bp

    app.register_blueprint(farmer_bp, url_prefix="/api/farmer")
    print("[INFO] Farmer API blueprint registered", flush=True)
except Exception as e:
    # Farmer API is optional; the core app should still run even if import fails.
    print(f"[WARNING] Failed to register Farmer API blueprint: {e}", flush=True)

print("[INFO] CrediLume Flask app initialized and ready", flush=True)

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))

model = None
_ARTIFACT_ERROR = None
_MODEL_FEATURES = []
_SHAP_EXPLAINER = None
_SHAP_ERROR = None


def _workspace_venv_python() -> str | None:
    candidate = os.path.join(_BASE_DIR, ".venv", "Scripts", "python.exe")
    return candidate if os.path.exists(candidate) else None


def _maybe_relaunch_with_workspace_venv() -> None:
    """If app.py is started with a Python that lacks project deps, re-run via the workspace venv."""
    current_python = os.path.abspath(sys.executable)
    venv_python = _workspace_venv_python()
    if not venv_python:
        return

    if os.path.abspath(venv_python) == current_python:
        return

    if importlib.util.find_spec("catboost") is not None:
        return

    env = os.environ.copy()
    env["CREDILUME_VENV_RELAUNCHED"] = "1"
    subprocess.run([venv_python, os.path.abspath(__file__)], check=False, env=env)
    raise SystemExit(0)


def _resolve_model_path() -> str:
    """Resolve model path from env override or primary CatBoost model."""
    env_path = (os.environ.get("MODEL_PATH") or "").strip()
    if env_path:
        candidate = env_path if os.path.isabs(env_path) else os.path.join(_BASE_DIR, env_path)
        if os.path.exists(candidate):
            return candidate

    # Primary CatBoost model in project root.
    primary_model = os.path.join(_BASE_DIR, "loan_default_model (1).pkl")
    if os.path.exists(primary_model):
        return primary_model

    # Return expected path so caller can raise a clear file-not-found error.
    return primary_model


def _ensure_sklearn_pickle_compatibility():
    """Allow loading pipelines serialized with scikit-learn 1.6.x on newer versions."""
    try:
        import sklearn.compose._column_transformer as column_transformer_mod

        if not hasattr(column_transformer_mod, "_RemainderColsList"):
            class _RemainderColsList(list):
                pass

            setattr(column_transformer_mod, "_RemainderColsList", _RemainderColsList)
    except Exception:
        # If compatibility patch fails, load will still raise with the real error.
        pass


def _load_artifacts():
    global model, _ARTIFACT_ERROR, _MODEL_FEATURES

    if model is not None:
        return

    if _ARTIFACT_ERROR is not None:
        raise RuntimeError(_ARTIFACT_ERROR)

    try:
        resolved_model_path = _resolve_model_path()
        if not os.path.exists(resolved_model_path):
            raise FileNotFoundError(
                f"Model not found: {resolved_model_path}. Expected: loan_default_model (1).pkl in project root."
            )

        _ensure_sklearn_pickle_compatibility()
        model = joblib_load(resolved_model_path)

        features = list(getattr(model, "feature_names_in_", []))
        if not features:
            raise RuntimeError("Model does not expose feature_names_in_. Re-export model pipeline with sklearn.")

        _MODEL_FEATURES = features
    except Exception as e:
        if isinstance(e, ModuleNotFoundError):
            missing_pkg = getattr(e, "name", "unknown")
            _ARTIFACT_ERROR = (
                f"Failed to load model artifacts: missing dependency '{missing_pkg}'. "
                f"Current Python: {sys.executable}. "
                "Start the app with run.ps1, run.bat, or .venv\\Scripts\\python.exe app.py."
            )
        else:
            _ARTIFACT_ERROR = f"Failed to load model artifacts: {e}"
        raise RuntimeError(_ARTIFACT_ERROR)


def _pipeline_parts():
    preprocessor = getattr(model, "named_steps", {}).get("preprocessor") if model is not None else None
    estimator = getattr(model, "named_steps", {}).get("model") if model is not None else None
    return preprocessor, estimator


def _matches_configured_class(label: Any, configured: str) -> bool:
    if not configured:
        return False

    label_text = str(label).strip().lower()
    configured_text = str(configured).strip().lower()
    if label_text == configured_text:
        return True

    try:
        return float(label) == float(configured)
    except Exception:
        return False


def _default_class_index(classes: list[Any]) -> int:
    configured_default = (os.environ.get("MODEL_DEFAULT_CLASS") or "").strip()
    configured_approval = (os.environ.get("MODEL_APPROVAL_CLASS") or "").strip()

    for idx, cls in enumerate(classes):
        if _matches_configured_class(cls, configured_default):
            return idx

    if configured_approval and len(classes) == 2:
        for idx, cls in enumerate(classes):
            if _matches_configured_class(cls, configured_approval):
                return 1 - idx

    for idx, cls in enumerate(classes):
        if _label_is_default(cls) is True:
            return idx
    if len(classes) == 2:
        as_str = set(map(str, classes))
        if as_str == {"0", "1"}:
            return classes.index(1) if 1 in classes else classes.index("1")
        return 1
    return 0


def _certainty_metrics(approval_probability: float) -> dict[str, Any]:
    approval_probability = float(max(0.0, min(1.0, approval_probability)))
    approval_percent = int(round(approval_probability * 100))
    certainty_percent = int(round(max(approval_probability, 1.0 - approval_probability) * 100))

    if certainty_percent >= 85:
        certainty_label = "High"
    elif certainty_percent >= 70:
        certainty_label = "Medium"
    else:
        certainty_label = "Low"

    return {
        "approval_percent": approval_percent,
        "certainty_percent": certainty_percent,
        "certainty_label": certainty_label,
        "certainty_explanation": "Approval chance shows the probability of approval. Model confidence shows how strongly the model supports approve or reject.",
    }


def _apply_credit_guardrail(approval_probability: float, cibil: float, dti_ratio: float) -> tuple[float, str | None]:
    """Cap over-optimistic approval probabilities for weak-credit profiles."""
    p = float(max(0.0, min(1.0, approval_probability)))
    dti = float(max(0.0, dti_ratio))
    score = float(cibil)

    cap = None
    note = None

    if score < 600:
        cap = 0.35 if dti >= 35 else 0.45
        note = "Very low credit score materially limits approval despite income strength."
    elif score < 650:
        cap = 0.50 if dti >= 35 else 0.55
        note = "Sub-prime credit profile is constraining approval odds."
    elif score < 700 and dti >= 45:
        cap = 0.60
        note = "Moderate credit and high DTI together lower lender comfort."

    if cap is not None and p > cap:
        return cap, note
    return p, None


def _get_float(form, name: str, default: float | None = None) -> float:
    raw = form.get(name)
    if raw is None or str(raw).strip() == "":
        if default is None:
            raise ValueError(f"Missing required field: {name}")
        return float(default)
    return float(raw)


def _normalize_term_months(form) -> tuple[float, str, str]:
    term_unit_display = str(form.get("term_unit") or "months").strip().lower()
    if term_unit_display not in {"months", "years"}:
        term_unit_display = "months"

    loan_term_value_display = ""
    raw_term_value_display = str(form.get("loan_term_value") or "").strip()
    if raw_term_value_display:
        try:
            parsed = float(raw_term_value_display)
            if np.isfinite(parsed) and parsed > 0:
                if term_unit_display == "years":
                    loan_term_value_display = raw_term_value_display
                else:
                    loan_term_value_display = str(int(round(parsed)))
        except Exception:
            pass

    loan_term = None
    try:
        loan_term = _get_float(form, "loan_term")
    except Exception:
        loan_term = None

    if loan_term is None or not np.isfinite(loan_term) or loan_term <= 0:
        term_value = _get_float(form, "loan_term_value", 120)
        unit = str(form.get("term_unit") or "months").strip().lower()
        loan_term = float(round(term_value * 12)) if unit == "years" else float(round(term_value))

    if not loan_term_value_display:
        loan_term_value_display = str(int(round(loan_term)))

    return float(loan_term), term_unit_display, loan_term_value_display


def _extract_context_values(context: dict[str, Any]) -> dict[str, Any]:
    """Extract and normalize context values to avoid redundant parsing."""
    return {
        "loan_amount": float(context.get("loan_amount") or 0),
        "tenure_months": int(context.get("tenure_months") or 120),
        "interest_rate": float(context.get("interest_rate") or 10),
        "income": float(context.get("income") or 0),
        "credit_score": int(context.get("credit_score") or 700),
        "loan_type": context.get("loan_type", "personal"),
        "age": int(context.get("age") or 35),
        "gender": context.get("gender", "not specified"),
    }


_CHAT_RELEVANT_KEYWORDS = {
    "loan", "emi", "interest", "rate", "tenure", "credit", "cibil", "income",
    "debt", "dti", "approval", "approved", "reject", "rejected", "lender",
    "mortgage", "repayment", "prepayment", "principal", "eligibility", "score",
    "finance", "financial", "borrow", "borrowing",
    "farmer", "agri", "agriculture", "crop", "irrigation", "kcc", "subsidy",
}

_CHAT_SMALLTALK_KEYWORDS = {
    "hi", "hello", "hey", "thanks", "thank", "ok", "okay", "help",
}

_CHAT_NUMERIC_REQUIRED_KEYWORDS = {
    "emi", "eligibility", "approval", "approved", "rejected",
    "tenure", "monthly", "loan amount", "interest rate", "monthly payment", "installment",
}

_CHAT_CALC_INTENT_MARKERS = {
    "calculate", "calc", "estimate", "check", "for me", "my ", "how much", "can i", "will i", "should i",
}

_CHAT_CONCEPTUAL_MARKERS = {
    "what is", "meaning", "mean", "explain", "difference", "vs", "define", "how does", "simple words",
}


def _normalize_chat_text(text: str) -> str:
    return " ".join(str(text or "").strip().lower().split())


def _is_relevant_chat_query(user_message: str) -> bool:
    text = _normalize_chat_text(user_message)
    if not text:
        return False

    tokens = set(text.replace("?", " ").replace("!", " ").replace(",", " ").split())
    if tokens.intersection(_CHAT_RELEVANT_KEYWORDS):
        return True

    if len(tokens) <= 3 and tokens.intersection(_CHAT_SMALLTALK_KEYWORDS):
        return True

    return False


def _requires_numeric_context(user_message: str) -> bool:
    text = _normalize_chat_text(user_message)
    if any(marker in text for marker in _CHAT_CONCEPTUAL_MARKERS):
        return False

    has_calc_intent = any(marker in text for marker in _CHAT_CALC_INTENT_MARKERS)
    has_numeric_topic = any(key in text for key in _CHAT_NUMERIC_REQUIRED_KEYWORDS)
    return has_calc_intent and has_numeric_topic


def _is_smalltalk_query(user_message: str) -> bool:
    text = _normalize_chat_text(user_message)
    tokens = set(text.replace("?", " ").replace("!", " ").replace(",", " ").split())
    return len(tokens) <= 4 and bool(tokens.intersection(_CHAT_SMALLTALK_KEYWORDS))


def _ensure_project_chat_structure(raw_text: str) -> str:
    text = str(raw_text or "").strip()
    if not text:
        return "Please ask your loan question in one line."

    if _normalize_chat_text(text) == "ask me anything about loan":
        return "Ask me anything about loan."

    def _qualitative_probability(value: float) -> str:
        if value < 10:
            return "very low"
        if value < 30:
            return "low"
        if value < 60:
            return "moderate"
        if value < 80:
            return "good"
        return "very high"

    def _de_percentify(sentence: str) -> str:
        line = sentence
        match = re.search(r"(\d+(?:\.\d+)?)%", line)
        if match and "approval" in line.lower():
            pct = float(match.group(1))
            label = _qualitative_probability(pct)
            line = re.sub(
                r"(?:of\s*)?\d+(?:\.\d+)?%",
                "",
                line,
                count=1,
                flags=re.IGNORECASE,
            )
            line = re.sub(r"\s{2,}", " ", line).strip(" .")
            if "probability" in line.lower():
                line = f"{line} ({label})"
            else:
                line = f"{line} with {label} probability"
        return line

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    cleaned = []
    for ln in lines:
        value = ln
        value = re.sub(r"^(summary|why this result|best moves now|key points|next step)\s*:\s*", "", value, flags=re.IGNORECASE)
        if value.startswith("- ") or value.startswith("• "):
            value = value[2:].strip()
        value = _de_percentify(value).strip()
        if value:
            cleaned.append(value)

    if not cleaned:
        return "Please ask your loan question in one line."

    concise = cleaned[:4]
    return "\n".join(concise)


def _has_minimum_numeric_context(extracted: dict[str, Any]) -> bool:
    return (
        float(extracted.get("loan_amount") or 0) > 0
        and int(extracted.get("tenure_months") or 0) > 0
        and float(extracted.get("interest_rate") or 0) > 0
    )


def _compute_emi(principal: float, months: float, apr: float):
    if not np.isfinite(principal) or principal <= 0:
        return None
    if not np.isfinite(months) or months <= 0:
        return None
    if not np.isfinite(apr) or apr < 0:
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


def _label_is_default(label) -> bool | None:
    text = str(label).strip().lower().replace("_", " ").replace("-", " ")
    if text in {"", "none", "nan"}:
        return None

    default_tokens = ("default", "defaulter", "bad", "reject", "rejected")
    non_default_tokens = ("non default", "no default", "good", "approve", "approved")

    if any(token in text for token in default_tokens):
        return True
    if any(token in text for token in non_default_tokens):
        return False

    try:
        return float(label) >= 0.5
    except Exception:
        return None


def _default_probability_from_model(input_df: pd.DataFrame) -> tuple[bool, float]:
    if model is None:
        raise RuntimeError("Model is not loaded")

    raw_pred = model.predict(input_df)[0]
    classes = list(getattr(model, "classes_", []))
    configured_approval = (os.environ.get("MODEL_APPROVAL_CLASS") or "").strip()

    default_pred = _label_is_default(raw_pred)
    if default_pred is None and configured_approval and len(classes) == 2:
        default_pred = not _matches_configured_class(raw_pred, configured_approval)
    if default_pred is None and len(classes) == 2 and set(map(str, classes)) == {"0", "1"}:
        default_pred = int(raw_pred) == 1
    if default_pred is None:
        default_pred = bool(raw_pred)

    default_prob = 1.0 if default_pred else 0.0

    if hasattr(model, "predict_proba"):
        try:
            probs = model.predict_proba(input_df)[0]
            if len(classes) == len(probs) and len(classes) > 0:
                default_idx = None
                for idx, cls in enumerate(classes):
                    if configured_approval and len(classes) == 2 and _matches_configured_class(cls, configured_approval):
                        continue

                    parsed = _label_is_default(cls)
                    if parsed is True:
                        default_idx = idx
                        break

                if default_idx is None:
                    default_idx = _default_class_index(classes)

                if default_idx is not None:
                    default_prob = float(probs[default_idx])
                elif len(probs) == 2:
                    default_prob = float(probs[1])
            elif len(probs) == 2:
                default_prob = float(probs[1])
        except Exception:
            pass

    default_prob = float(max(0.0, min(1.0, default_prob)))
    return bool(default_pred), default_prob


def _build_model_input(form, income, loan_amount, loan_term, cibil, interest_rate, existing_emi):
    loan_type_ui = (form.get("loan_type") or "personal").strip().lower()
    applicant_profile = (form.get("applicant_profile") or "salaried").strip().lower()
    applicant_gender = (form.get("applicant_gender") or "male").strip().title()

    disallowed_by_profile = {
        "student": {"home", "business"},
    }
    disallowed = disallowed_by_profile.get(applicant_profile, set())
    if loan_type_ui in disallowed:
        raise ValueError(
            "Invalid combination: Student profile supports Education or Personal loan type."
        )

    applicant_age = _get_float(form, "applicant_age", 35)
    monthly_income = (income / 12.0) if income > 0 else 0.0

    emi_tuple = _compute_emi(loan_amount, loan_term, interest_rate)
    dti_ratio = 0.0
    if emi_tuple is not None and monthly_income > 0:
        dti_ratio = ((emi_tuple[0] + max(0.0, existing_emi)) / monthly_income) * 100.0

    purpose_map = {
        "personal": "p1",
        "home": "p2",
        "education": "p3",
        "business": "p4",
    }

    profile_to_credit = {
        "salaried": "EXP",
        "self_employed": "EQUI",
        "business_owner": "CRIF",
        "student": "EXP",
    }

    # Keep defaults for backward compatibility, but let API callers pass realistic metadata.
    region = (form.get("region") or "North").strip().title()
    secured_by = (form.get("secured_by") or "home").strip().lower()
    occupancy_type = (form.get("occupancy_type") or "pr").strip().lower()
    loan_limit = (form.get("loan_limit") or "cf").strip().lower()

    base = {
        "loan_limit": loan_limit,
        "Gender": applicant_gender,
        "approv_in_adv": "nopre",
        "loan_type": "type1",
        "loan_purpose": purpose_map.get(loan_type_ui, "p1"),
        "Credit_Worthiness": "l1",
        "open_credit": "nopc",
        "business_or_commercial": "nob/c",
        "loan_amount": float(loan_amount),
        "term": float(loan_term),
        "Neg_ammortization": "not_neg",
        "interest_only": "not_int",
        "lump_sum_payment": "not_lpsm",
        "construction_type": "sb",
        "occupancy_type": occupancy_type,
        "Secured_by": secured_by,
        "total_units": "1U",
        "income": float(income),
        "credit_type": profile_to_credit.get(applicant_profile, "EXP"),
        "Credit_Score": float(cibil),
        "co-applicant_credit_type": "CIB",
        "age": float(applicant_age),
        "submission_of_application": "to_inst",
        "Region": region,
        "Security_Type": "direct",
        "dtir1": float(max(0.0, dti_ratio)),
    }

    row = {feature: base.get(feature, np.nan) for feature in _MODEL_FEATURES}
    input_df = pd.DataFrame([row], columns=_MODEL_FEATURES)

    return input_df, loan_type_ui, applicant_profile, emi_tuple, dti_ratio


def _format_inr(amount: float) -> str:
    try:
        return f"Rs {amount:,.2f}"
    except Exception:
        return f"Rs {amount}"


def _original_feature_name(transformed_name: str) -> str:
    if transformed_name.startswith("num__"):
        return transformed_name[5:]
    if transformed_name.startswith("cat__"):
        trimmed = transformed_name[5:]
        matching = [f for f in _MODEL_FEATURES if trimmed == f or trimmed.startswith(f + "_")]
        if matching:
            return max(matching, key=len)
        return trimmed.split("_", 1)[0]
    return transformed_name


def _improvement_hint(feature_name: str) -> str | None:
    hints = {
        "Credit_Score": "Improve credit score by reducing utilization and clearing dues on time.",
        "dtir1": "Reduce DTI below 35% by lowering loan size or existing EMI.",
        "loan_amount": "Lower requested loan amount or increase down payment.",
        "income": "Show additional verifiable income to improve affordability.",
        "term": "Shorten tenure if monthly cash flow allows.",
        "age": "Co-applicant with stronger profile can reduce risk.",
    }
    return hints.get(feature_name)


def _compute_shap_breakdown(input_df: pd.DataFrame, approval_probability: float) -> dict[str, Any]:
    global _SHAP_EXPLAINER, _SHAP_ERROR

    certainty = _certainty_metrics(approval_probability)

    if shap is None:
        return {
            "available": False,
            "error": "SHAP not installed. Install 'shap' to enable model-level explainability.",
            "top_risk_factors": [],
            "top_supporting_factors": [],
            "fastest_improvements": [],
            "approval_percent": certainty["approval_percent"],
            "certainty_percent": certainty["certainty_percent"],
            "certainty_label": certainty["certainty_label"],
            "certainty_explanation": certainty["certainty_explanation"],
            "confidence_percent": certainty["certainty_percent"],
            "confidence_label": certainty["certainty_label"],
            "confidence_explanation": certainty["certainty_explanation"],
        }

    preprocessor, estimator = _pipeline_parts()
    if preprocessor is None or estimator is None:
        return {
            "available": False,
            "error": "Model pipeline does not expose preprocessor/model steps.",
            "top_risk_factors": [],
            "top_supporting_factors": [],
            "fastest_improvements": [],
            "approval_percent": certainty["approval_percent"],
            "certainty_percent": certainty["certainty_percent"],
            "certainty_label": certainty["certainty_label"],
            "certainty_explanation": certainty["certainty_explanation"],
            "confidence_percent": certainty["certainty_percent"],
            "confidence_label": certainty["certainty_label"],
            "confidence_explanation": certainty["certainty_explanation"],
        }

    if _SHAP_ERROR is not None:
        return {
            "available": False,
            "error": _SHAP_ERROR,
            "top_risk_factors": [],
            "top_supporting_factors": [],
            "fastest_improvements": [],
            "approval_percent": certainty["approval_percent"],
            "certainty_percent": certainty["certainty_percent"],
            "certainty_label": certainty["certainty_label"],
            "certainty_explanation": certainty["certainty_explanation"],
            "confidence_percent": certainty["certainty_percent"],
            "confidence_label": certainty["certainty_label"],
            "confidence_explanation": certainty["certainty_explanation"],
        }

    try:
        transformed = preprocessor.transform(input_df)
        feature_names = list(preprocessor.get_feature_names_out())

        if _SHAP_EXPLAINER is None:
            _SHAP_EXPLAINER = shap.TreeExplainer(estimator)

        shap_values = _SHAP_EXPLAINER.shap_values(transformed)
        classes = list(getattr(model, "classes_", []))
        default_idx = _default_class_index(classes) if classes else 0

        if isinstance(shap_values, list):
            row_values = np.asarray(shap_values[default_idx])[0]
        else:
            shap_arr = np.asarray(shap_values)
            if shap_arr.ndim == 3:
                row_values = shap_arr[0, :, default_idx]
            elif shap_arr.ndim == 2:
                row_values = shap_arr[0]
            else:
                row_values = shap_arr.reshape(-1)

        aggregated: dict[str, float] = {}
        for name, contrib in zip(feature_names, row_values):
            key = _original_feature_name(str(name))
            aggregated[key] = float(aggregated.get(key, 0.0) + float(contrib))

        total_abs = float(sum(abs(v) for v in aggregated.values()))
        ordered = sorted(aggregated.items(), key=lambda item: abs(item[1]), reverse=True)

        def _to_item(feature: str, value: float) -> dict[str, Any]:
            impact_pct = (abs(value) / total_abs * 100.0) if total_abs > 0 else 0.0
            return {
                "feature": feature,
                "contribution": round(value, 4),
                "impact_percent": round(impact_pct, 1),
            }

        top_risk = [
            _to_item(f, v)
            for f, v in ordered
            if v > 0
        ][:5]
        top_supporting = [
            _to_item(f, v)
            for f, v in ordered
            if v < 0
        ][:5]

        improvement_set = []
        for item in top_risk:
            hint = _improvement_hint(item["feature"])
            if hint and hint not in improvement_set:
                improvement_set.append(hint)

        return {
            "available": True,
            "error": None,
            "top_risk_factors": top_risk,
            "top_supporting_factors": top_supporting,
            "fastest_improvements": improvement_set[:3],
            "approval_percent": certainty["approval_percent"],
            "certainty_percent": certainty["certainty_percent"],
            "certainty_label": certainty["certainty_label"],
            "certainty_explanation": certainty["certainty_explanation"],
            "confidence_percent": certainty["certainty_percent"],
            "confidence_label": certainty["certainty_label"],
            "confidence_explanation": certainty["certainty_explanation"],
        }
    except Exception as exc:
        _SHAP_ERROR = f"SHAP failed: {exc}"
        return {
            "available": False,
            "error": _SHAP_ERROR,
            "top_risk_factors": [],
            "top_supporting_factors": [],
            "fastest_improvements": [],
            "approval_percent": certainty["approval_percent"],
            "certainty_percent": certainty["certainty_percent"],
            "certainty_label": certainty["certainty_label"],
            "certainty_explanation": certainty["certainty_explanation"],
            "confidence_percent": certainty["certainty_percent"],
            "confidence_label": certainty["certainty_label"],
            "confidence_explanation": certainty["certainty_explanation"],
        }


def _detect_suspicious_inputs(
    income: float,
    loan_amount: float,
    cibil: float,
    applicant_age: float,
    existing_emi: float,
    dti_ratio: float,
    interest_rate: float,
) -> dict[str, Any]:
    flags = []
    points = 0

    monthly_income = income / 12.0 if income > 0 else 0.0

    if income <= 0:
        flags.append("Income is zero or missing while requesting a loan.")
        points += 30

    if income > 0 and loan_amount / max(income, 1.0) > 8:
        flags.append("Requested loan is unusually high versus annual income.")
        points += 25

    if applicant_age < 21 and loan_amount > 5_000_000:
        flags.append("Very young applicant requesting a high-value loan.")
        points += 20

    if monthly_income > 0 and existing_emi > monthly_income * 0.8:
        flags.append("Declared existing EMI is unusually high versus monthly income.")
        points += 20

    if cibil < 550 and income > 2_000_000:
        flags.append("High income claim with very low credit score requires verification.")
        points += 15

    if dti_ratio > 75:
        flags.append("Projected DTI exceeds 75%, indicating repayment stress or data mismatch.")
        points += 20

    if interest_rate < 2 or interest_rate > 45:
        flags.append("Interest rate input is outside typical retail lending range.")
        points += 10

    score = int(max(0, min(100, points)))
    if score >= 55:
        level = "high"
    elif score >= 25:
        level = "medium"
    else:
        level = "low"

    return {
        "risk_level": level,
        "risk_score": score,
        "flags": flags,
        "needs_manual_review": score >= 25,
    }


def _build_roadmap(payload: dict[str, Any]) -> dict[str, Any]:
    cibil = float(payload.get("cibil_score") or 0)
    dti = float(payload.get("dti_percent") or 0)
    existing_emi = float(payload.get("existing_emi") or 0)
    income = float(payload.get("income_annum") or 0)

    target_dti = 35
    recommended_max_emi = max(0.0, (income / 12.0) * 0.35 - existing_emi)
    if cibil < 600:
        target_cibil = min(650, int(cibil + 40))
    elif cibil < 650:
        target_cibil = min(690, int(cibil + 35))
    elif cibil < 700:
        target_cibil = min(720, int(cibil + 25))
    else:
        target_cibil = min(780, max(700, int(cibil + 30)))

    day_30 = [
        "Set auto-pay for all active EMIs and card dues.",
        "Bring revolving credit utilization below 30%.",
        "Check credit report for errors and raise disputes if needed.",
    ]
    day_60 = [
        "Clear overdue amounts first; keep missed-payment count at zero.",
        "Close or reduce one high-interest obligation.",
        "Avoid new unsecured loans/cards during recovery period.",
    ]
    day_90 = [
        f"Target DTI below {target_dti}% and maintain it for 2 billing cycles.",
        f"Target credit score near {target_cibil} (realistic 2-3 month step-up).",
        "Re-apply with lower loan-to-income ratio if still borderline.",
    ]

    return {
        "target_dti_percent": target_dti,
        "target_credit_score": target_cibil,
        "recommended_max_safe_emi": round(recommended_max_emi, 2),
        "plan_30_days": day_30,
        "plan_60_days": day_60,
        "plan_90_days": day_90,
    }


def _prepare_simulation_form(data: dict[str, Any]) -> dict[str, Any]:
    defaults = {
        "income_annum": 1_200_000,
        "loan_amount": 500_000,
        "cibil_score": 700,
        "loan_term": 120,
        "interest_rate": 10,
        "existing_emi": 0,
        "loan_type": "personal",
        "applicant_profile": "salaried",
        "applicant_age": 35,
        "applicant_gender": "male",
        "term_unit": "months",
        "loan_term_value": 120,
    }
    merged = {**defaults, **(data or {})}
    return merged


def _simulate_what_if(data: dict[str, Any], base_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    base_form = _prepare_simulation_form(data)
    resolved_base_payload = base_payload or _predict_payload(
        base_form,
        include_xai=False,
        include_fraud=False,
        include_roadmap=False,
    )
    base_approval = float(resolved_base_payload.get("approval_probability") or 0)

    scenarios = [
        ("Reduce loan amount by 10%", {"loan_amount": float(base_form["loan_amount"]) * 0.9}),
        ("Reduce loan amount by 20%", {"loan_amount": float(base_form["loan_amount"]) * 0.8}),
        ("Increase annual income by 15%", {"income_annum": float(base_form["income_annum"]) * 1.15}),
        ("Improve credit score by 40 points", {"cibil_score": min(900, float(base_form["cibil_score"]) + 40)}),
        ("Reduce existing EMI by 25%", {"existing_emi": max(0, float(base_form["existing_emi"]) * 0.75)}),
        ("Reduce interest rate by 1.5%", {"interest_rate": max(4, float(base_form["interest_rate"]) - 1.5)}),
        ("Reduce tenure by 24 months", {"loan_term": max(12, float(base_form["loan_term"]) - 24)}),
    ]

    evaluated = []
    for label, override in scenarios:
        variant_form = {**base_form, **override}
        variant_payload = _predict_payload(
            variant_form,
            include_xai=False,
            include_fraud=False,
            include_roadmap=False,
        )
        approval_prob = float(variant_payload.get("approval_probability") or 0)
        evaluated.append(
            {
                "scenario": label,
                "approval_probability": round(approval_prob, 4),
                "delta": round(approval_prob - base_approval, 4),
                "prediction_text": variant_payload.get("prediction_text"),
                "dti_percent": variant_payload.get("dti_percent"),
            }
        )

    evaluated.sort(key=lambda item: item["approval_probability"], reverse=True)
    first_flip = next((item for item in evaluated if item["approval_probability"] >= 0.5), None)

    return {
        "base": {
            "approval_probability": round(base_approval, 4),
            "prediction_text": resolved_base_payload.get("prediction_text"),
            "dti_percent": resolved_base_payload.get("dti_percent"),
        },
        "scenarios": evaluated,
        "first_approval_flip": first_flip,
    }


def _chat_with_groq(
    user_message: str,
    context: dict[str, Any],
    history: list[dict[str, str]],
):
    groq_client = _get_groq_client()
    if groq_client is None:
        return None

    extracted = _extract_context_values(context)
    loan_amount = extracted["loan_amount"]
    tenure_months = extracted["tenure_months"]
    interest_rate = extracted["interest_rate"]
    income = extracted["income"]
    credit_score = extracted["credit_score"]

    mode = str(context.get("mode") or "standard").strip().lower()

    if mode == "farmer":
        system_prompt = (
            "You are CrediLume Farmer Mode advisor for Indian agri-loans. "
            "Answer for crop, irrigation, seasonal cash flow, agri EMI, and repayment planning. "
            "Use plain language for non-technical users and avoid jargon. "
            "Keep responses concise, practical, and tailored only to the user's exact question. "
            "If user sends a short follow-up (for example, only a number), use chat history and context. "
            "If user says hello/hi, reply in 1-2 short lines only. "
            "Prefer at most 2-4 short lines. "
            "Do not give legal guarantees or final approval promises. "
            "Use qualitative wording (very low/low/moderate/high chance) instead of exact percentages unless user explicitly asks for numbers. "
            "Do not use fixed templates like Summary/Key points/30-60-90 unless user explicitly asks for that format. "
            "If question is unrelated to loans/agri-credit/EMI/credit score/repayment, reply exactly: Ask me anything about loan."
        )
    else:
        system_prompt = (
            "You are CrediLume's professional loan advisor. "
            "Answer in clear, practical language for loan, EMI, and credit topics. "
            "Use beginner-friendly explanations for terms like DTI, interest rate, credit score, tenure, and prepayment. "
            "Keep responses concise and tailored to the exact user question. "
            "Use natural wording (do not repeat the same template every time). "
            "If the user sends a short follow-up like a number, use conversation history and context to interpret it. "
            "If user says hello/hi, reply in 1-2 short lines only. "
            "Prefer at most 2-4 short lines. "
            "If user asks something outside loans/credit, politely say you can only help with loan topics. "
            "If important numbers are missing, ask for only the required fields. "
            "Use qualitative wording (very low/low/moderate/high chance) instead of exact percentages unless user explicitly asks for numbers. "
            "Do not use fixed templates like Summary/Key points/30-60-90 unless user explicitly asks for that format. "
            "If question is unrelated to loans/agri-credit/EMI/credit score/repayment, reply exactly: Ask me anything about loan."
        )

    context_parts: list[str] = []
    if loan_amount > 0:
        context_parts.append(f"loan_amount={loan_amount}")
    if tenure_months > 0:
        context_parts.append(f"tenure_months={tenure_months}")
    if interest_rate > 0:
        context_parts.append(f"interest_rate={interest_rate}")
    if income > 0:
        context_parts.append(f"income={income}")
    if credit_score > 0:
        context_parts.append(f"credit_score={credit_score}")

    if mode == "farmer":
        for key in ["crop_type", "irrigation_type", "repayment_history", "purpose", "district"]:
            value = str(context.get(key) or "").strip()
            if value:
                context_parts.append(f"{key}={value}")
        annual_income = float(context.get("annual_income") or 0)
        seasonal_income = float(context.get("seasonal_income") or 0)
        if annual_income > 0:
            context_parts.append(f"annual_income={annual_income}")
        if seasonal_income > 0:
            context_parts.append(f"seasonal_income={seasonal_income}")

    context_line = f"Context: {', '.join(context_parts)}" if context_parts else ""

    messages = [{"role": "system", "content": system_prompt}]
    for item in (history or [])[-6:]:
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": str(content)})

    user_content = user_message
    if context_line:
        user_content = f"{context_line}\nQuestion: {user_content}"

    messages.append(
        {
            "role": "user",
            "content": user_content,
        }
    )

    candidates = [
        GROQ_MODEL,
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "llama-3.1-70b-versatile",
    ]
    seen = set()
    model_candidates = [m for m in candidates if m and not (m in seen or seen.add(m))]

    for model_name in model_candidates:
        try:
            completion = groq_client.chat.completions.create(
                model=model_name,
                messages=messages,  # type: ignore[arg-type]
                temperature=0.35,
                max_tokens=260,
            )

            if completion.choices and completion.choices[0].message:
                response_text = (completion.choices[0].message.content or "").strip()

                # Light formatting cleanup: remove markdown fences and extra blank lines.
                if response_text.startswith("```"):
                    response_text = response_text.replace("```", "").strip()

                response_text = "\n".join([line.rstrip() for line in response_text.splitlines() if line.strip()])
                if response_text:
                    return _ensure_project_chat_structure(response_text)
        except Exception as e:
            print(f"[WARNING] Groq chat failed for model '{model_name}': {e}", flush=True)

    return None


def _build_chat_logic_snapshot(context: dict[str, Any]) -> dict[str, Any]:
    """Build deterministic model-driven insights to pair with LLM chat output."""
    try:
        form = {
            "loan_amount": context.get("loan_amount", 0),
            "loan_term_value": context.get("tenure_months", 120),
            "term_unit": "months",
            "interest_rate": context.get("interest_rate", 10),
            "income_annum": context.get("income", 0),
            "cibil_score": context.get("credit_score", 700),
            "loan_type": context.get("loan_type", "personal"),
            "applicant_age": context.get("age", 35),
            "applicant_gender": context.get("gender", "male"),
            "applicant_profile": context.get("applicant_profile", "salaried"),
            "existing_emi": context.get("existing_emi", 0),
        }

        payload = _predict_payload(
            form,
            include_xai=True,
            include_fraud=True,
            include_roadmap=True,
        )
        what_if = _simulate_what_if(dict(form), base_payload=payload)

        xai = payload.get("xai") or {}
        top_risk = (xai.get("top_risk_factors") or [])[:2]
        top_support = (xai.get("top_supporting_factors") or [])[:2]
        fastest_improvements = (xai.get("fastest_improvements") or [])[:3]
        roadmap = payload.get("roadmap") or {}
        scenarios = (what_if.get("scenarios") or [])[:3]

        return {
            "ok": True,
            "prediction_text": payload.get("prediction_text"),
            "approval_probability": payload.get("approval_probability"),
            "model_certainty_percent": payload.get("model_certainty_percent"),
            "dti_percent": payload.get("dti_percent"),
            "emi_monthly": payload.get("emi_monthly"),
            "fraud_risk_level": (payload.get("fraud_check") or {}).get("risk_level"),
            "top_risk_factors": top_risk,
            "top_supporting_factors": top_support,
            "fastest_improvements": fastest_improvements,
            "suggestions": (payload.get("suggestions") or [])[:3],
            "roadmap": {
                "target_dti_percent": roadmap.get("target_dti_percent"),
                "target_credit_score": roadmap.get("target_credit_score"),
                "recommended_max_safe_emi": roadmap.get("recommended_max_safe_emi"),
                "plan_30_days": (roadmap.get("plan_30_days") or [])[:3],
                "plan_60_days": (roadmap.get("plan_60_days") or [])[:3],
                "plan_90_days": (roadmap.get("plan_90_days") or [])[:3],
            },
            "what_if": {
                "base": what_if.get("base") or {},
                "best_scenarios": scenarios,
                "first_approval_flip": what_if.get("first_approval_flip"),
            },
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _compose_logic_prefix(snapshot: dict[str, Any]) -> str:
    if not snapshot or not snapshot.get("ok"):
        return ""

    approval_pct = round(float(snapshot.get("approval_probability") or 0) * 100, 2)
    certainty_pct = int(snapshot.get("model_certainty_percent") or 0)
    dti = snapshot.get("dti_percent")
    dti_text = f"{dti}%" if dti is not None else "N/A"

    emi_text = snapshot.get("emi_monthly") or "N/A"
    risk_level = str(snapshot.get("fraud_risk_level") or "low").lower()
    roadmap = snapshot.get("roadmap") or {}
    what_if = snapshot.get("what_if") or {}
    best_flip = what_if.get("first_approval_flip") or {}
    target_dti = roadmap.get("target_dti_percent")
    target_credit = roadmap.get("target_credit_score")

    target_line = ""
    if target_dti is not None or target_credit is not None:
        target_line = (
            f"- Plan targets: DTI <= {target_dti if target_dti is not None else 'N/A'}%, "
            f"credit near {target_credit if target_credit is not None else 'N/A'}\n"
        )

    flip_line = ""
    if best_flip:
        scenario = best_flip.get("scenario") or "N/A"
        ap = round(float(best_flip.get("approval_probability") or 0) * 100, 2)
        flip_line = f"- Best what-if: {scenario} -> {ap}% approval\n"

    return (
        "Quick model insight from app logic:\n"
        f"- Decision: {snapshot.get('prediction_text', 'N/A')}\n"
        f"- Approval chance: {approval_pct}%\n"
        f"- Model confidence: {certainty_pct}%\n"
        f"- Estimated EMI: {emi_text}\n"
        f"- DTI impact: {dti_text}\n"
        f"- Consistency risk: {risk_level}\n"
        f"{target_line}"
        f"{flip_line}"
    )


def _safe_error_payload(form, message: str):
    return {
        "prediction_text": f"Error: {message}",
        "health_score": 0,
        "reasons": [],
        "suggestions": [],
        "cibil_info": [],
        "guardrail_note": None,
        "advisor_summary": None,
        "advisor_advice": [],
        "advisor_warnings": [],
        "dti_percent": None,
        "loan_amount": form.get("loan_amount", ""),
        "loan_term": form.get("loan_term", ""),
        "income_annum": form.get("income_annum", ""),
        "cibil_score": form.get("cibil_score", ""),
        "interest_rate": form.get("interest_rate", "10"),
        "existing_emi": form.get("existing_emi", "0"),
        "loan_type": form.get("loan_type", "personal"),
        "applicant_profile": form.get("applicant_profile", "salaried"),
        "term_unit": form.get("term_unit", "months"),
        "loan_term_value": form.get("loan_term_value", ""),
    }


@app.route("/")
def home():
    print("[INFO] Serving homepage", flush=True)
    return render_template("index.html")


@app.route("/health")
def health():
    print("[INFO] Health check", flush=True)
    return {"status": "ok", "app": "CrediLume"}



def _predict_payload(
    form,
    include_xai: bool = True,
    include_fraud: bool = True,
    include_roadmap: bool = True,
):
    _load_artifacts()

    income = _get_float(form, "income_annum")
    loan_amount = _get_float(form, "loan_amount")
    cibil = _get_float(form, "cibil_score")

    loan_term, term_unit_display, loan_term_value_display = _normalize_term_months(form)

    interest_rate = _get_float(form, "interest_rate", 10)
    existing_emi = _get_float(form, "existing_emi", 0)

    input_df, loan_type, applicant_profile, emi_tuple, dti_ratio = _build_model_input(
        form=form,
        income=income,
        loan_amount=loan_amount,
        loan_term=loan_term,
        cibil=cibil,
        interest_rate=interest_rate,
        existing_emi=existing_emi,
    )

    default_prediction, default_probability = _default_probability_from_model(input_df)
    approval_probability = 1.0 - default_probability
    applicant_age = _get_float(form, "applicant_age", 35)

    guardrail_note = None
    adjusted_probability, guardrail_note = _apply_credit_guardrail(approval_probability, cibil, dti_ratio)
    approval_probability = adjusted_probability
    default_probability = 1.0 - approval_probability
    approval_prediction = 1 if approval_probability >= 0.5 else 0

    health_score = int((cibil / 900.0) * 60 + max(0.0, 1.0 - (loan_amount / max(income, 1.0))) * 40)
    health_score = max(0, min(100, health_score))

    reasons = []
    suggestions = []
    cibil_info = []

    if approval_prediction == 0:
        reasons.append("Model indicates higher default risk for this profile")
        suggestions.append("Try lower loan amount or shorter term")
    else:
        reasons.append("Model indicates manageable default risk")
        suggestions.append("Maintain strong repayment history after approval")

    if cibil < 580:
        reasons.append("Credit score is in a very high-risk range")
        suggestions.append("Clear overdue/late accounts first before applying for a larger loan")
        suggestions.append("Keep card utilization below 30% and avoid new unsecured debt")
        suggestions.append("Review bureau report and dispute inaccurate negative entries")
        cibil_info.append("Scores below 580 usually need a repair phase before mainstream approval")
    elif cibil < 650:
        reasons.append("Credit score is in a riskier range")
        suggestions.append("Maintain on-time payments for the next 3-6 months")
        suggestions.append("Reduce card utilization and outstanding balances")
        cibil_info.append("Scores below 650 often get stricter loan terms")
    else:
        cibil_info.append("Higher credit score generally improves approval odds")

    advisor_warnings = []
    if dti_ratio >= 50:
        advisor_warnings.append("EMI burden is very high against monthly income")
    elif dti_ratio >= 40:
        advisor_warnings.append("EMI burden is high; consider reducing loan amount")
    elif dti_ratio >= 30:
        advisor_warnings.append("EMI burden is moderate; avoid adding new debt")

    if loan_term >= 240:
        advisor_warnings.append("Long tenure increases total interest significantly")

    if interest_rate >= 18:
        advisor_warnings.append("High APR; compare offers before finalizing")

    advisor_advice = [
        "Keep EMI plus existing debt within a comfortable monthly limit",
        "Maintain emergency funds before committing to a long tenure",
        "Avoid missed payments to protect credit score",
    ]

    if loan_type == "education":
        advisor_advice.insert(0, "Check moratorium and interest capitalization terms")
    elif loan_type == "home":
        advisor_advice.insert(0, "Review fixed vs floating rate implications carefully")
    elif loan_type == "business":
        advisor_advice.insert(0, "Align EMI dates with business cash-flow cycles")

    emi_monthly = emi_interest = emi_total = None
    dti_percent = None
    if emi_tuple is not None:
        emi_monthly = _format_inr(emi_tuple[0])
        emi_interest = _format_inr(emi_tuple[1])
        emi_total = _format_inr(emi_tuple[2])
        dti_percent = int(round(max(0.0, min(200.0, dti_ratio))))

    advisor_summary = None
    if emi_monthly is not None:
        advisor_summary = (
            f"Estimated EMI is {emi_monthly} at {interest_rate:.1f}% annual interest. "
            f"Debt-to-income impact is about {dti_percent if dti_percent is not None else 0}%."
        )

    result = "Loan Likely Approved" if approval_prediction == 1 else "Loan Likely Rejected"
    certainty = _certainty_metrics(approval_probability)

    if guardrail_note:
        reasons.append(guardrail_note)
        if cibil < 650:
            suggestions.append("Improve credit score first before increasing requested loan size.")

    intelligence = {
        "xai": {
            "available": False,
            "error": None,
            "top_risk_factors": [],
            "top_supporting_factors": [],
            "fastest_improvements": [],
            "approval_percent": certainty["approval_percent"],
            "certainty_percent": certainty["certainty_percent"],
            "certainty_label": certainty["certainty_label"],
            "certainty_explanation": certainty["certainty_explanation"],
            "confidence_percent": certainty["certainty_percent"],
            "confidence_label": certainty["certainty_label"],
            "confidence_explanation": certainty["certainty_explanation"],
        },
        "fraud_check": {
            "risk_level": "low",
            "risk_score": 0,
            "flags": [],
            "needs_manual_review": False,
        },
        "roadmap": {},
    }

    if include_xai:
        intelligence["xai"] = _compute_shap_breakdown(input_df, approval_probability)

    if include_fraud:
        intelligence["fraud_check"] = _detect_suspicious_inputs(
            income=income,
            loan_amount=loan_amount,
            cibil=cibil,
            applicant_age=applicant_age,
            existing_emi=existing_emi,
            dti_ratio=float(max(0.0, dti_ratio)),
            interest_rate=interest_rate,
        )

    payload = {
        "prediction_text": f"{result} (Approval Probability: {round(approval_probability * 100, 2)}%)",
        "approval_probability": float(approval_probability),
        "default_probability": float(default_probability),
        "model_certainty_percent": certainty["certainty_percent"],
        "model_certainty_label": certainty["certainty_label"],
        "reasons": reasons,
        "suggestions": suggestions,
        "cibil_info": cibil_info,
        "health_score": health_score,
        "cibil_score": cibil,
        "guardrail_note": guardrail_note,
        "advisor_summary": advisor_summary,
        "advisor_advice": advisor_advice[:6],
        "advisor_warnings": advisor_warnings[:6],
        "emi_monthly": emi_monthly,
        "emi_total_interest": emi_interest,
        "emi_total_cost": emi_total,
        "dti_percent": dti_percent,
        "income_annum": income,
        "loan_amount": loan_amount,
        "loan_term": loan_term,
        "loan_term_value": loan_term_value_display,
        "term_unit": term_unit_display,
        "interest_rate": interest_rate,
        "loan_type": loan_type,
        "applicant_profile": applicant_profile,
        "existing_emi": existing_emi,
        "applicant_age": applicant_age,
        "xai": intelligence["xai"],
        "fraud_check": intelligence["fraud_check"],
        "roadmap": {},
    }

    if include_roadmap:
        payload["roadmap"] = _build_roadmap(payload)

    return payload


@app.route("/predict", methods=["POST"])
def predict():
    try:
        payload = _predict_payload(request.form)
        return render_template("index.html", **payload)
    except Exception as e:
        return render_template("index.html", **_safe_error_payload(request.form, str(e))), 400


@app.route("/predict_json", methods=["POST"])
def predict_json():
    print("[INFO] /predict_json request received", flush=True)
    try:
        source = request.get_json(silent=True) if request.is_json else request.form
        payload = _predict_payload(source)
        what_if = _simulate_what_if(dict(source or {}), base_payload=payload)
        print("[INFO] /predict_json completed successfully", flush=True)
        return jsonify(
            {
                "ok": True,
                "prediction_text": payload.get("prediction_text"),
                "approval_probability": payload.get("approval_probability"),
                "default_probability": payload.get("default_probability"),
                "health_score": payload.get("health_score"),
                "reasons": payload.get("reasons") or [],
                "suggestions": payload.get("suggestions") or [],
                "cibil_info": payload.get("cibil_info") or [],
                "cibil_score": payload.get("cibil_score"),
                "guardrail_note": payload.get("guardrail_note"),
                "advisor_summary": payload.get("advisor_summary"),
                "advisor_advice": payload.get("advisor_advice") or [],
                "advisor_warnings": payload.get("advisor_warnings") or [],
                "dti_percent": payload.get("dti_percent"),
                "xai": payload.get("xai") or {},
                "fraud_check": payload.get("fraud_check") or {},
                "roadmap": payload.get("roadmap") or {},
                "what_if": what_if,
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/what_if", methods=["POST"])
def what_if_simulator():
    try:
        data = request.get_json(silent=True) if request.is_json else request.form.to_dict()
        output = _simulate_what_if(dict(data or {}))
        return jsonify({"ok": True, "what_if": output})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/roadmap", methods=["POST"])
def roadmap():
    try:
        source = request.get_json(silent=True) if request.is_json else request.form
        payload = _predict_payload(source, include_xai=False, include_fraud=False, include_roadmap=True)
        return jsonify({"ok": True, "roadmap": payload.get("roadmap") or {}})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/fraud_check", methods=["POST"])
def fraud_check():
    try:
        source = request.get_json(silent=True) if request.is_json else request.form
        payload = _predict_payload(source, include_xai=False, include_fraud=True, include_roadmap=False)
        return jsonify({"ok": True, "fraud_check": payload.get("fraud_check") or {}})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/predict_advanced", methods=["POST"])
def predict_advanced():
    try:
        source = request.get_json(silent=True) if request.is_json else request.form
        payload = _predict_payload(source)
        payload["what_if"] = _simulate_what_if(dict(source or {}), base_payload=payload)
        return jsonify({"ok": True, "result": payload})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/chat_advisor", methods=["POST"])
def chat_advisor():
    """Simple advisor endpoint used by index template chat widget."""
    try:
        data = request.get_json() or {}
        user_message = (data.get("message") or "").strip()
        context = data.get("context", {})
        history = data.get("history") or []

        if not user_message:
            return jsonify(
                {
                    "ok": True,
                    "provider": "guardrail",
                    "response": "Please type your loan question first. I can then give a short, clear answer.",
                }
            )

        if not _is_relevant_chat_query(user_message):
            return jsonify(
                {
                    "ok": True,
                    "provider": "guardrail",
                    "response": "Ask me anything about loan.",
                }
            )

        if _is_smalltalk_query(user_message):
            return jsonify(
                {
                    "ok": True,
                    "provider": "guardrail",
                    "response": _ensure_project_chat_structure(
                        "Hi! I can help with EMI, DTI, interest rates, credit score, eligibility, and repayment planning."
                    ),
                }
            )

        extracted = _extract_context_values(context)
        loan_amount = extracted["loan_amount"]
        tenure_months = extracted["tenure_months"]
        interest_rate = extracted["interest_rate"]
        income = extracted["income"]
        credit_score = extracted["credit_score"]

        emi_tuple = _compute_emi(loan_amount, tenure_months, interest_rate)
        emi_value = emi_tuple[0] if emi_tuple else 0

        if _requires_numeric_context(user_message) and not _has_minimum_numeric_context(extracted):
            mode = str(context.get("mode") or "standard").strip().lower()
            if mode == "farmer":
                guidance = (
                    "For an exact farmer-loan calculation, share: loan amount, tenure (months), and interest rate. "
                    "Income helps for affordability and DTI checks."
                )
            else:
                guidance = (
                    "For an exact loan calculation, share: loan amount, tenure (months), and interest rate. "
                    "Income helps for affordability and DTI checks."
                )
            return jsonify({"ok": True, "provider": "guardrail", "response": _ensure_project_chat_structure(guidance)})

        if GROQ_API_KEY and Groq is not None:
            try:
                response_text = _chat_with_groq(user_message, context, history)
                if response_text:
                    return jsonify(
                        {
                            "ok": True,
                            "response": _ensure_project_chat_structure(response_text.strip()),
                            "provider": "groq",
                        }
                    )
            except Exception as e:
                print(f"[WARNING] /chat_advisor Groq primary path failed: {e}", flush=True)
                # Fall through to Gemini and then deterministic fallback.
                pass

        if GEMINI_API_KEY and genai is not None:
            try:
                _ensure_gemini_configured()
            except Exception:
                pass

            prompt = (
                "You are a concise loan advisor. Keep reply simple and short. "
                "Return: 1-line summary, 3 short action bullets, 1 risk line.\n"
                f"User message: {user_message}\n"
                f"Loan amount: {loan_amount}, Tenure months: {tenure_months}, Interest: {interest_rate}, "
                f"Income: {income}, Credit score: {credit_score}, EMI: {emi_value}. "
                "If numbers are 0/missing, avoid repeating them and provide general guidance."
            )

            gemini_model_cls = getattr(genai, "GenerativeModel", None)
            if gemini_model_cls is not None:
                configured_model = (os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash").strip()
                candidates = [configured_model, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
                seen = set()
                model_candidates = [m for m in candidates if m and not (m in seen or seen.add(m))]

                for model_name in model_candidates:
                    try:
                        model_gemini = gemini_model_cls(model_name)
                        response = model_gemini.generate_content(prompt)
                        gemini_text = (response.text or "").strip()
                        if gemini_text:
                            return jsonify(
                                {
                                    "ok": True,
                                    "response": _ensure_project_chat_structure(gemini_text),
                                    "provider": f"gemini:{model_name}",
                                }
                            )
                    except Exception as e:
                        print(f"[WARNING] Gemini call failed for model '{model_name}': {e}", flush=True)

        fallback = (
            "Summary: Unable to fetch live AI response right now.\n"
            "Do this now:\n"
            "- Keep EMIs paid on time with auto-pay.\n"
            "- Reduce current debt and avoid new unsecured loans.\n"
            "- Improve credit score and document stable income.\n"
            "Watch out: High debt-to-income can trigger rejection."
        )

        if str(context.get("mode") or "").strip().lower() == "farmer":
            fallback = (
                "Summary: Unable to fetch live Farmer AI response right now.\n"
                "Do this now:\n"
                "- Align repayment with harvest cycles and seasonal cash flow.\n"
                "- Use eligible subsidy, KCC, and crop insurance options.\n"
                "- Lower existing debt before increasing working-capital loan size.\n"
                "Watch out: Irregular seasonal income can stress repayment capacity."
            )
        return jsonify(
            {
                "ok": True,
                "response": _ensure_project_chat_structure(fallback),
                "provider": "fallback",
            }
        )

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


if __name__ == "__main__":
    if os.environ.get("CREDILUME_VENV_RELAUNCHED") != "1":
        _maybe_relaunch_with_workspace_venv()
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    use_reloader = False
    app.run(host="127.0.0.1", port=port, debug=debug, use_reloader=use_reloader)
    