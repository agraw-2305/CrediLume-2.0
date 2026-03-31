# CrediLume Model Testing Guide

## App Architecture Overview

### Technology Stack
- **Backend:** Flask (Python 3.13)
- **ML Model:** CatBoost classifier (loan_default_model (1).pkl)
- **Explainability:** SHAP (provides feature contribution breakdown)
- **AI Providers:** Groq → Google Gemini → Deterministic fallback
- **Frontend:** Vanilla JS + TailwindCSS
- **Configuration:** Environment variables (.env)

### Available Endpoints

| Endpoint | Method | Purpose | Input Type |
|----------|--------|---------|-----------|
| `/` | GET | Main page | N/A |
| `/health` | GET | Health check | N/A |
| `/predict` | POST | Form submission (redirects to index) | Form data |
| `/predict_json` | POST | Comprehensive prediction response | JSON/Form |
| `/predict_advanced` | POST | XAI + fraud + roadmap + what-if | JSON/Form |
| `/what_if` | POST | Scenario simulation (7 scenarios) | JSON/Form |
| `/roadmap` | POST | 30/60/90 day improvement plan | JSON/Form |
| `/fraud_check` | POST | Input consistency check | JSON/Form |
| `/chat_advisor` | POST | Groq-powered chatbot | JSON (message + context) |

---

## How the App Works

### 1. **Form Submission Flow** (UI-based)
```
User fills form → Click "Check eligibility" → 
Immediate /predict_advanced call → 
Advanced Intelligence panel populates →
Auto-scroll to results
```

### 2. **Smart Decision Guide** (5 card groups)
- **Decision Confidence:** ML model confidence (%) with label (High/Medium/Low)
- **Decision Factors:** Top risk + supporting factors with SHAP impact scores
- **What-if analysis:** 7 scenarios showing approval probability changes
- **Input check:** Consistency check with risk level (0-100 scale)
- **30/60/90 roadmap:** Target improvements for creditworthiness

### 3. **AI Advisory** (Chatbot)
- User asks question about their loan eligibility
- Groq LLM processes question + loan context + chat history
- Returns conversational explanation
- Falls back to Gemini → deterministic text if Groq unavailable

---

## Test Input Data (CSV Format)

### Sample 1: High-Likelihood Approval
```csv
loan_amount,applicant_age,applicant_gender,loan_type,applicant_profile,income_annum,cibil_score
750000,32,male,personal,salaried,1500000,750
```
**Expected Result:**
- High approval probability (~85%+)
- Low default risk (~5-10%)
- Confidence: High
- Risk factor: Debt-to-income ratio (if high)
- Supporting factor: High credit score impact

---

### Sample 2: Medium Approval Probability
```csv
loan_amount,applicant_age,applicant_gender,loan_type,applicant_profile,income_annum,cibil_score
500000,35,female,home,self_employed,800000,680
```
**Expected Result:**
- Medium approval probability (~50-65%)
- Medium default risk (~20-30%)
- Confidence: Medium
- Risk factors: Self-employed profile, moderate credit score
- Supportive factors: Good income, reasonable DTI

---

### Sample 3: Low Approval Probability (Risky)
```csv
loan_amount,applicant_age,applicant_gender,loan_type,applicant_profile,income_annum,cibil_score
1200000,28,male,business,business_owner,400000,580
```
**Expected Result:**
- Low approval probability (~20-30%)
- High default risk (~50-65%)
- Confidence: High (high risk detected)
- Risk factors: High DTI, low credit score, business profile
- Suggestion: Reduce loan or improve credit score

---

### Sample 4: Edge Case (Young, High Income)
```csv
loan_amount,applicant_age,applicant_gender,loan_type,applicant_profile,income_annum,cibil_score
300000,23,female,education,student,0,650
```
**Expected Result:**
- Low approval probability (student profile)
- Age warning may show (< 25)
- Risk factor: Student status, zero income
- Suggestion: Become employed first, or use guarantor

---

### Sample 5: Senior with Great Credit
```csv
loan_amount,applicant_age,applicant_gender,loan_type,applicant_profile,income_annum,cibil_score
200000,58,male,personal,salaried,2000000,800
```
**Expected Result:**
- High approval probability (~90%+)
- Very low default risk (~2-5%)
- Confidence: Very High
- Risk factor: Age (< 65 years to retirement)
- Supporting factors: Excellent credit, high income, low DTI

---

## How to Test via UI (Browser)

### Quick Test (60 seconds)
1. Open `http://localhost:5000` in browser
2. Hard refresh: `Ctrl+F5` (clear cache)
3. Fill in Sample 1 data above
4. Click **"Check eligibility"** button
5. Verify:
   - Button shows "Checking..." (loading state)
   - Results panel appears below with:
     - Decision Confidence (%) and label
     - Top risk factors with percentages
     - Supporting factors
     - What-if scenarios table
     - 30/60/90 roadmap

---

## How to Test via API (PowerShell/curl)

### Test 1: Comprehensive Prediction (JSON)
```powershell
$url = "http://localhost:5000/predict_json"
$body = @{
    loan_amount = 750000
    applicant_age = 32
    applicant_gender = "male"
    loan_type = "personal"
    applicant_profile = "salaried"
    income_annum = 1500000
    cibil_score = 750
    loan_term_value = 120
} | ConvertTo-Json

Invoke-WebRequest -Uri $url -Method POST -Body $body -ContentType "application/json" | 
    Select-Object -ExpandProperty Content | ConvertFrom-Json | ConvertTo-Json -Depth 10
```

**Response Keys:**
```
{
  "ok": true,
  "prediction_text": "...",
  "approval_probability": 0.95,
  "default_probability": 0.05,
  "health_score": 95,
  "xai": {
    "top_risk_factors": [{factor: "...", importance: 0.28}, ...],
    "top_supporting_factors": [{factor: "...", importance: 0.15}, ...],
    "confidence_percent": 92,
    "confidence_label": "High"
  },
  "fraud_check": {
    "risk_level": 5,
    "flags": [],
    "consistency_check": "OK"
  },
  "roadmap": {
    "30_days": [{target: "...", metric: "...", current: "..."}, ...],
    "60_days": [...],
    "90_days": [...]
  },
  "what_if": {
    "increase_income_10pct": {"new_approval_prob": 0.96, "delta": 0.01},
    ...
  }
}
```

---

### Test 2: What-If Simulator Only
```powershell
$url = "http://localhost:5000/what_if"
$body = @{
    loan_amount = 500000
    applicant_age = 35
    income_annum = 800000
    cibil_score = 680
} | ConvertTo-Json

Invoke-WebRequest -Uri $url -Method POST -Body $body -ContentType "application/json" | 
    Select-Object -ExpandProperty Content
```

**Response Example:**
```json
{
  "ok": true,
  "what_if": {
    "increase_income_10pct": {
      "scenario": "Increase annual income by 10%",
      "new_approval_prob": 0.72,
      "delta": 0.08,
      "will_approve": true
    },
    "decrease_loan_10pct": {
      "scenario": "Decrease loan amount by 10%",
      "new_approval_prob": 0.71,
      "delta": 0.07,
      "will_approve": true
    },
    ...
  }
}
```

---

### Test 3: Fraud/Consistency Check
```powershell
$url = "http://localhost:5000/fraud_check"
$body = @{
    income_annum = 400000
    loan_amount = 1200000
    applicant_age = 28
    cibil_score = 580
} | ConvertTo-Json

Invoke-WebRequest -Uri $url -Method POST -Body $body -ContentType "application/json" | 
    Select-Object -ExpandProperty Content
```

**Response Example:**
```json
{
  "ok": true,
  "fraud_check": {
    "risk_level": 72,
    "flags": [
      "High debt-to-income ratio (300%)",
      "Credit score below 600",
      "Age < 25 (if applicable)"
    ],
    "consistency_check": "HIGH_RISK"
  }
}
```

---

### Test 4: Chatbot (AI Advisor)
```powershell
$url = "http://localhost:5000/chat_advisor"
$body = @{
    message = "My credit score is 680. Should I apply for a 500k loan?"
    context = @{
        cibil_score = 680
        loan_amount = 500000
        income_annum = 800000
        approval_probability = 0.65
    }
    history = @()
} | ConvertTo-Json

Invoke-WebRequest -Uri $url -Method POST -Body $body -ContentType "application/json" -Headers @{"Content-Type"="application/json"} | 
    Select-Object -ExpandProperty Content
```

**Response Example:**
```json
{
  "ok": true,
  "provider": "groq",
  "message": "Your credit score of 680 puts you in a moderate range. With a loan amount of 500k against an income of 800k, your debt-to-income ratio is 62.5%, which is on the higher side. Most lenders prefer DTI below 50%. To improve approval chances, consider: 1) Increasing your income, 2) Taking a smaller loan (e.g., 350k), or 3) Boosting your credit score to 700+."
}
```

---

## Model Features (What the CatBoost Model Expects)

Based on the `feature_names_in_` extraction, these are the key features:
- `loan_amount`
- `applicant_age`
- `applicant_gender` (encoded)
- `loan_type` (encoded)
- `applicant_profile` (encoded)
- `income_annum`
- `cibil_score`
- Derived: `dti_ratio` (loan_amount / income_annum)

---

## Validation Checklist

### Backend (app.py)
- [ ] Model loads successfully (check terminal for errors)
- [ ] `/health` returns 200 OK
- [ ] SHAP explainer loads (or gracefully degrades if unavailable)
- [ ] Groq API key loaded from .env (check terminal output)
- [ ] All endpoints respond without 500 errors

### Frontend (browser)
- [ ] Page loads at http://localhost:5000
- [ ] Form inputs render correctly
- [ ] Currency symbol updates with dropdown
- [ ] Tenure slider works (1-30 years)
- [ ] Interest rate slider works (1-30%)

### Functionality
- [ ] Click "Check eligibility" with valid data → results load
- [ ] Loading state shows ("Checking...")
- [ ] Results scroll into view automatically
- [ ] Decision Confidence shows % + label
- [ ] Risk factors display with percentages
- [ ] What-if scenarios show 7 rows
- [ ] 30/60/90 roadmap shows 3 timeline items
- [ ] Plain-language factors readable (not technical variable names)

### AI Features (Optional)
- [ ] Chatbot opens (click AI assistant icon)
- [ ] Send message → receives Groq response
- [ ] Response is conversational (not error)
- [ ] Chat history persists in session

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "No model pickle found" | Ensure `loan_default_model (1).pkl` exists in project root |
| "No module named 'catboost'" | Run `pip install -r requirements.txt` and restart app |
| SHAP shows `available: False` | Normal if SHAP not critical; factors still computed |
| Chatbot returns error | Check `GROQ_API_KEY` in .env is set correctly |
| Button doesn't respond | Hard refresh browser (Ctrl+F5); check browser console for JS errors |
| Results not updating | Check `/predict_advanced` endpoint returns 200 in network tab |

---

## Sample CSV for Batch Testing

**Save as `test_inputs.csv`:**
```csv
loan_amount,applicant_age,applicant_gender,loan_type,applicant_profile,income_annum,cibil_score,expected_approval_prob
750000,32,male,personal,salaried,1500000,750,high
500000,35,female,home,self_employed,800000,680,medium
1200000,28,male,business,business_owner,400000,580,low
300000,23,female,education,student,0,650,very_low
200000,58,male,personal,salaried,2000000,800,very_high
600000,40,female,home,salaried,1200000,720,high
400000,29,male,personal,self_employed,600000,650,medium
900000,45,male,business,business_owner,1500000,700,medium_high
250000,25,female,education,student,100000,600,very_low
350000,50,female,personal,salaried,1000000,780,very_high
```

---

## Performance Notes

- **First request:** ~2-3 seconds (model loading + SHAP initialization)
- **Subsequent requests:** ~500-800ms (prediction + SHAP breakdown)
- **What-if simulation:** +200ms (7 scenario predictions)
- **Groq chat:** +1-2 seconds (API latency)

---

## Output Language Mapping

The app translates technical feature names to plain English:

| Internal Name | User-Facing |
|---------------|-------------|
| `Credit_Score` | Credit score |
| `dtir1` / `dti_ratio` | Debt-to-income ratio |
| `applicant_age` | Age |
| `applicant_profile` | Employment type |
| `loan_type` | Loan type |
| `monthly_salary` | Monthly income |

---

## Next Steps

1. Start the Flask app: `python app.py`
2. Open browser: `http://localhost:5000`
3. Hard refresh: `Ctrl+F5`
4. Test with **Sample 1** from above
5. Verify all 5 result card groups populate
6. Try **Sample 2** and **Sample 3** to see different confidence levels
7. (Optional) Test chatbot with AI questions
8. Check browser console (F12) for any JS errors

