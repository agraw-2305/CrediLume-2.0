# CrediLume

Loan eligibility, EMI planning, explainable insights, and Farmer Mode evaluation in one Flask app.

## Overview

CrediLume supports two user flows:

1. Standard Mode
- ML-backed approval prediction
- EMI, total interest, repayment, DTI and affordability context
- Advanced APIs for what-if simulation, roadmap, fraud checks, and explainability support

2. Farmer Mode
- Agri-focused inputs and evaluation workflow
- Deterministic farm financial calculations
- Rule-based farmer scoring and plain-language insights
- Optional AI suggestion layer with safe fallback text
- Optional ML fallback for approval probability

## Key Features

- Flask backend with web UI and JSON APIs
- Model loading via environment-configured paths
- Groq-first chat support with Gemini fallback (optional)
- Farmer-specific endpoint under /api/farmer
- Deploy-ready with render.yaml and Gunicorn

## Decision Flow (Detailed)

- In Standard Mode, the app first validates incoming profile and loan fields, then runs the configured model from MODEL_PATH.
- EMI, repayment, and affordability values are calculated separately so users can understand payment impact beyond approval probability.
- Advanced routes (predict_advanced, what_if, roadmap, fraud_check) are designed for explainability and scenario planning.
- The what-if route helps compare candidate changes like tenure, amount, and rate before taking a decision.
- The roadmap route returns a practical 30/60/90 improvement sequence for stronger future eligibility.
- In Farmer Mode, backend financials always run first (seasonal income, annual income, repayment load, safe limit).
- Rule-based farmer scoring is always available, so farmer evaluation works even when external AI services are unavailable.
- AI text is treated as an enhancement layer for narrative suggestions and does not replace deterministic financial outputs.
- If AI text is unavailable, fallback guidance is returned so the UI still provides actionable recommendations.
- Farmer response payload is separated into financials, scoring, insights, and meta for reliable frontend rendering.
- The frontend applies validation before evaluation and only sends complete farmer input sets to avoid noisy predictions.
- This architecture keeps outputs stable, explainable, and production-friendly while remaining responsive for interactive use.

## Tech Stack

- Backend: Flask, Python
- ML: scikit-learn, CatBoost, SHAP
- Data: NumPy, Pandas, SciPy
- AI providers: Groq, Google Gemini (optional)
- Deployment: Gunicorn, Render

```text
.
├── backend/
│   ├── app.py
│   ├── loan_fin.py
│   ├── requirements.txt
│   ├── render.yaml
│   ├── .env.example
│   ├── loan_default_model (1).pkl
│   ├── fraud_target_encoder.pkl
│   ├── routes/
│   │   └── farmer_api.py
│   ├── services/
│   │   ├── agri_ai.py
│   │   ├── farmer_calculations.py
│   │   ├── farmer_model.py
│   │   └── farmer_scoring.py
│   ├── run.bat
│   └── run.ps1
└── frontend/
    ├── static/
    │   ├── calculator.js
    │   ├── farmer.js
    │   └── theme.js
    └── templates/
        ├── index.html
        ├── index_new.html
        └── premium.html
```

## Quick Start (Windows)

1. Create and activate virtual environment

```powershell
python -m venv .venv
& .\.venv\Scripts\Activate.ps1
```

2. Install dependencies

```powershell
pip install -r requirements.txt
```

3. Configure environment

Copy .env.example to .env and set required values.

4. Run app

```powershell
cd backend
python app.py
```

Open: http://127.0.0.1:5000

## Environment Variables

Core runtime:

- FLASK_DEBUG
- FLASK_RELOADER
- PORT

Standard model:

- MODEL_PATH=loan_default_model (1).pkl

Farmer mode:

- FARMER_ENCODER_PATH=fraud_target_encoder.pkl
- FARMER_MODEL_PATH (optional override if you have a dedicated farmer model file)

AI providers:

- GROQ_API_KEY
- GROQ_MODEL
- GEMINI_API_KEY
- AGRI_AI_API_KEY
- AGRI_AI_MODEL
- AGRI_GEMINI_API_KEY
- AGRI_GEMINI_MODEL

## API Endpoints

Standard:

- GET / : Web UI
- GET /health : Health check
- POST /predict : Form-based prediction
- POST /predict_json : JSON prediction response
- POST /predict_advanced : Full result including advanced insights
- POST /what_if : Scenario simulator
- POST /roadmap : 30/60/90 action roadmap
- POST /fraud_check : Input fraud/suspicion checks
- POST /chat_advisor : Chat advisor response

Farmer:

- POST /api/farmer/evaluate : Farmer financials, score, insights, and metadata

## Farmer Evaluate Payload (example)

```json
{
  "farmer_age": 36,
  "farm_experience": 12,
  "land_size": 5,
  "crop_type": "Wheat",
  "irrigation_type": "Irrigated",
  "harvests_per_year": 2,
  "yield_per_acre": 18,
  "market_price": 2300,
  "repayment_history": "Good",
  "seasonal_expense": 80000,
  "existing_debt": 60000,
  "loan_amount": 250000,
  "interest_rate": 10.5,
  "tenure_months": 24,
  "purpose": "Seeds"
}
```

## Deployment (Render)

Build:

```bash
pip install -r requirements.txt
```

Start:

```bash
cd backend
gunicorn app:app --bind 0.0.0.0:$PORT
```

Ensure model files are present in the deployed environment:

- loan_default_model (1).pkl
- fraud_target_encoder.pkl

## Troubleshooting

1. Model not loading
- Verify MODEL_PATH points to an existing file.
- Confirm dependencies are installed from requirements.txt.

2. Farmer encoder not loading
- Verify FARMER_ENCODER_PATH points to fraud_target_encoder.pkl.

3. AI response missing
- App still works without AI keys.
- Check Groq/Gemini keys only if AI output is needed.

## License

MIT License.
