# CrediLume API Test Script (PowerShell)
# Run these commands in PowerShell to test the app endpoints

# ===========================
# TEST 1: Health Check
# ===========================
Write-Host "TEST 1: Health Check..."
Invoke-WebRequest -Uri "http://localhost:5000/health" -Method GET | Select-Object StatusCode, @{N='Body';E={$_.Content}}

Write-Host "`n"

# ===========================
# TEST 2: High-Approval Case
# ===========================
Write-Host "TEST 2: High-Approval Applicant..."
$body1 = @{
    loan_amount = 750000
    applicant_age = 32
    applicant_gender = "male"
    loan_type = "personal"
    applicant_profile = "salaried"
    income_annum = 1500000
    cibil_score = 750
    loan_term_value = 120
} | ConvertTo-Json

$response1 = Invoke-WebRequest -Uri "http://localhost:5000/predict_json" -Method POST -Body $body1 -ContentType "application/json"
$data1 = $response1.Content | ConvertFrom-Json
Write-Host "Status: $($data1.ok)"
Write-Host "Approval Probability: $($data1.approval_probability * 100)%"
Write-Host "Default Risk: $($data1.default_probability * 100)%"
Write-Host "Health Score: $($data1.health_score)"
Write-Host "Decision Confidence: $($data1.xai.confidence_percent)% ($($data1.xai.confidence_label))"
Write-Host ""
Write-Host "Top Risk Factors:"
$data1.xai.top_risk_factors | ForEach-Object { Write-Host "  - $($_.factor): $([Math]::Round($_.importance * 100))%" }
Write-Host ""
Write-Host "Top Supporting Factors:"
$data1.xai.top_supporting_factors | ForEach-Object { Write-Host "  - $($_.factor): $([Math]::Round($_.importance * 100))%" }

Write-Host "`n"

# ===========================
# TEST 3: Medium-Risk Case
# ===========================
Write-Host "TEST 3: Medium-Risk Applicant..."
$body2 = @{
    loan_amount = 500000
    applicant_age = 35
    applicant_gender = "female"
    loan_type = "home"
    applicant_profile = "self_employed"
    income_annum = 800000
    cibil_score = 680
    loan_term_value = 180
} | ConvertTo-Json

$response2 = Invoke-WebRequest -Uri "http://localhost:5000/predict_json" -Method POST -Body $body2 -ContentType "application/json"
$data2 = $response2.Content | ConvertFrom-Json
Write-Host "Status: $($data2.ok)"
Write-Host "Approval Probability: $($data2.approval_probability * 100)%"
Write-Host "Default Risk: $($data2.default_probability * 100)%"
Write-Host "Health Score: $($data2.health_score)"
Write-Host "Decision Confidence: $($data2.xai.confidence_percent)% ($($data2.xai.confidence_label))"

Write-Host "`n"

# ===========================
# TEST 4: High-Risk Case
# ===========================
Write-Host "TEST 4: High-Risk Applicant..."
$body3 = @{
    loan_amount = 1200000
    applicant_age = 28
    applicant_gender = "male"
    loan_type = "business"
    applicant_profile = "business_owner"
    income_annum = 400000
    cibil_score = 580
    loan_term_value = 120
} | ConvertTo-Json

$response3 = Invoke-WebRequest -Uri "http://localhost:5000/predict_json" -Method POST -Body $body3 -ContentType "application/json"
$data3 = $response3.Content | ConvertFrom-Json
Write-Host "Status: $($data3.ok)"
Write-Host "Approval Probability: $($data3.approval_probability * 100)%"
Write-Host "Default Risk: $($data3.default_probability * 100)%"
Write-Host "Health Score: $($data3.health_score)"
Write-Host "Decision Confidence: $($data3.xai.confidence_percent)% ($($data3.xai.confidence_label))"
Write-Host ""
Write-Host "Consistency Check: $($data3.fraud_check.consistency_check)"
Write-Host "Risk Level: $($data3.fraud_check.risk_level)/100"
if ($data3.fraud_check.flags) {
    Write-Host "Flags:"
    $data3.fraud_check.flags | ForEach-Object { Write-Host "  ⚠️ $_" }
}

Write-Host "`n"

# ===========================
# TEST 5: What-If Scenarios
# ===========================
Write-Host "TEST 5: What-If Scenarios..."
$body4 = @{
    loan_amount = 500000
    applicant_age = 35
    income_annum = 800000
    cibil_score = 680
} | ConvertTo-Json

$response4 = Invoke-WebRequest -Uri "http://localhost:5000/what_if" -Method POST -Body $body4 -ContentType "application/json"
$data4 = $response4.Content | ConvertFrom-Json
Write-Host "What-If Scenarios:"
$data4.what_if | Get-Member -MemberType NoteProperty | Select-Object -ExpandProperty Name | ForEach-Object {
    $scenario = $data4.what_if.$_
    $delta = [Math]::Round($scenario.delta * 100)
    Write-Host "  • $($scenario.scenario)"
    Write-Host "    New Approval: $([Math]::Round($scenario.new_approval_prob * 100))% (delta: +$delta%)"
}

Write-Host "`n"

# ===========================
# TEST 6: 30/60/90 Roadmap
# ===========================
Write-Host "TEST 6: 30/60/90 Day Improvement Roadmap..."
$body5 = @{
    loan_amount = 500000
    applicant_age = 35
    income_annum = 800000
    cibil_score = 680
} | ConvertTo-Json

$response5 = Invoke-WebRequest -Uri "http://localhost:5000/roadmap" -Method POST -Body $body5 -ContentType "application/json"
$data5 = $response5.Content | ConvertFrom-Json
if ($data5.ok) {
    Write-Host "30-Day Plan:"
    $data5.roadmap."30_days" | ForEach-Object { Write-Host "  • $($_.target)" }
    Write-Host ""
    Write-Host "60-Day Plan:"
    $data5.roadmap."60_days" | ForEach-Object { Write-Host "  • $($_.target)" }
    Write-Host ""
    Write-Host "90-Day Plan:"
    $data5.roadmap."90_days" | ForEach-Object { Write-Host "  • $($_.target)" }
}

Write-Host "`n"

# ===========================
# TEST 7: Chatbot (Optional)
# ===========================
Write-Host "TEST 7: Chat Advisor..."
$body6 = @{
    message = "My credit score is 680. Should I apply for a 500k loan?"
    context = @{
        cibil_score = 680
        loan_amount = 500000
        income_annum = 800000
        approval_probability = 0.65
        dti_percent = 62.5
    }
    history = @()
} | ConvertTo-Json

try {
    $response6 = Invoke-WebRequest -Uri "http://localhost:5000/chat_advisor" -Method POST -Body $body6 -ContentType "application/json"
    $data6 = $response6.Content | ConvertFrom-Json
    if ($data6.ok) {
        Write-Host "Provider: $($data6.provider)"
        Write-Host "Response: $($data6.message)"
    } else {
        Write-Host "Chat Error: $($data6.error)"
    }
} catch {
    Write-Host "Chat Advisor Error: $_"
}

Write-Host "`n===========================`n"
Write-Host "✅ All tests completed!"
Write-Host "`nNote: This tests the API directly. For UI testing:`n  1. Open http://localhost:5000 in browser`n  2. Fill form with sample data`n  3. Click 'Check eligibility'"
