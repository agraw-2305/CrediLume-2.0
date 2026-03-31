from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

try:
    from groq import Groq
except Exception:  # pragma: no cover - optional dependency
    Groq = None  # type: ignore[assignment]

try:
    import google.generativeai as genai
except Exception:  # pragma: no cover - optional dependency
    genai = None  # type: ignore[assignment]


def _build_prompt(financials: Dict[str, Any], scoring: Dict[str, Any]) -> str:
    return (
        "You are a practical agri-loan assistant for Indian farmers.\n"
        "The backend numbers are authoritative; do not override them.\n\n"
        "Task: Return exactly 4 concise bullet points for the Optional AI Suggestion box.\n"
        "Rules:\n"
        "- Make bullets specific to this farmer profile (no generic repeated template).\n"
        "- Include at least one concrete number from inputs (income, EMI, repayment, approval probability, or risk band).\n"
        "- Keep each bullet 10-22 words; actionable and clear.\n"
        "- Focus on practical steps: subsidy/scheme, crop-risk mitigation, repayment structure, documentation, cash-flow improvements.\n"
        "- No legal guarantees, no promises, no markdown headers.\n\n"
        "Inputs (JSON):\n"
        f"{json.dumps({'financials': financials, 'scoring': scoring}, ensure_ascii=False)}\n"
    )


def _normalize_ai_suggestion(raw_text: str) -> str:
    """Normalize provider output into clean bullet lines for UI rendering."""
    text = (raw_text or "").strip()
    if not text:
        return ""

    if text.startswith("```"):
        text = text.replace("```", "").strip()

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    cleaned: list[str] = []
    for line in lines:
        # Remove common numbering/bullet prefixes and re-apply consistent bullet style.
        while line and line[:2] in {"- ", "• "}:
            line = line[2:].strip()
        while line.startswith("*"):
            line = line[1:].strip()
        if line[:2].isdigit() and line[2:3] in {".", ")"}:
            line = line[3:].strip()
        if line:
            cleaned.append(line.rstrip("."))

    # Keep a compact output for the farmer panel.
    cleaned = cleaned[:4]
    return "\n".join([f"- {line}." for line in cleaned])


def call_agri_ai(
    *,
    financials: Dict[str, Any],
    scoring: Dict[str, Any],
) -> Optional[Dict[str, str]]:
    """Optional AI layer for farmer insights.

    - Uses GROQ_API_KEY / GROQ_MODEL if available.
    - Returns a dict of textual insights, or None if unavailable/fails.
    """

    prompt = _build_prompt(financials, scoring)

    # 1) Try Groq first (preferred)
    groq_key = (os.environ.get("AGRI_AI_API_KEY") or os.environ.get("GROQ_API_KEY") or "").strip()
    groq_model = (os.environ.get("AGRI_AI_MODEL") or os.environ.get("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()
    if groq_key and Groq is not None:
        try:
            print("[DEBUG] Initializing Groq client for agri_ai", flush=True)
            client = Groq(api_key=groq_key)
            candidates = [
                groq_model,
                "llama-3.3-70b-versatile",
                "llama-3.1-8b-instant",
                "llama-3.1-70b-versatile",
            ]
            seen = set()
            model_candidates = [m for m in candidates if m and not (m in seen or seen.add(m))]

            for model_name in model_candidates:
                try:
                    completion = client.chat.completions.create(
                        model=model_name,
                        messages=[
                            {
                                "role": "system",
                                "content": (
                                    "You are a regulated-style agri-credit assistant. "
                                    "Never give legal guarantees or promise approval. "
                                    "You sit behind a bank's decision engine and only explain results."
                                ),
                            },
                            {"role": "user", "content": prompt},
                        ],
                        temperature=0.45,
                        max_tokens=280,
                    )
                    content = (completion.choices[0].message.content or "").strip()
                    if content:
                        suggestion = _normalize_ai_suggestion(content)
                        return {
                            "risk_assessment": "",
                            "crop_recommendation": "",
                            "repayment_capacity": "",
                            "eligibility_summary": "",
                            "ai_suggestion": suggestion or content,
                        }
                except Exception as e:
                    print(f"[WARNING] Groq call in agri_ai failed for model '{model_name}': {e}", flush=True)
        except Exception as e:
            print(f"[WARNING] Groq call in agri_ai failed: {e}", flush=True)
            pass


    # 2) Fallback to Gemini if available
    gemini_key = (os.environ.get("AGRI_GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY") or "").strip()
    gemini_model_name = (os.environ.get("AGRI_GEMINI_MODEL") or "gemini-2.5-flash").strip()
    if gemini_key and genai is not None and hasattr(genai, "configure"):
        try:
            getattr(genai, "configure")(api_key=gemini_key)
            model_cls = getattr(genai, "GenerativeModel", None)
            if model_cls is None:
                return None
            candidates = [gemini_model_name, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
            seen = set()
            model_candidates = [m for m in candidates if m and not (m in seen or seen.add(m))]

            for model_name in model_candidates:
                try:
                    model = model_cls(model_name)
                    resp = model.generate_content(prompt)
                    content = (getattr(resp, "text", "") or "").strip()
                    if content:
                        suggestion = _normalize_ai_suggestion(content)
                        return {
                            "risk_assessment": "",
                            "crop_recommendation": "",
                            "repayment_capacity": "",
                            "eligibility_summary": "",
                            "ai_suggestion": suggestion or content,
                        }
                except Exception as e:
                    print(f"[WARNING] Agri Gemini call failed for model '{model_name}': {e}", flush=True)
        except Exception as e:
            print(f"[WARNING] Gemini setup failed in agri_ai: {e}", flush=True)
            return None

    return None

