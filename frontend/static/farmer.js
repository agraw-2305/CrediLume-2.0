// Farmer Mode / Agri-Loan demo logic + smooth mode switch
(function () {
  'use strict';

  const STORAGE_KEY = 'credilume-mode';
  const MODE_STANDARD = 'standard';
  const MODE_FARMER = 'farmer';
  let farmerAiPieChart = null;

  const $ = (id) => document.getElementById(id);

  function clamp(n, min, max) {
    n = Number(n);
    if (!Number.isFinite(n)) return min;
    return Math.max(min, Math.min(max, n));
  }

  function inr(value) {
    const v = Number(value);
    if (!Number.isFinite(v)) return '₹—';
    try {
      return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(v);
    } catch {
      return '₹' + Math.round(v).toLocaleString('en-IN');
    }
  }

  function calculateEMI(principal, months, annualRate) {
    principal = Number(principal);
    months = Number(months);
    annualRate = Number(annualRate);
    if (!(principal > 0) || !(months > 0) || !(annualRate >= 0)) return null;

    const r = (annualRate / 100) / 12;
    let emi;
    if (r === 0) emi = principal / months;
    else {
      const pow = Math.pow(1 + r, months);
      emi = principal * (r * pow) / (pow - 1);
    }
    const total = emi * months;
    return { emi, total, interest: Math.max(0, total - principal) };
  }

  // Reserved crop-volatility mapping for future UI enhancements.
  const CROP_RISK = {
    Wheat: 0.25,
    Rice: 0.35,
    Sugarcane: 0.30,
    Maize: 0.40,
    Cotton: 0.55,
    Pulses: 0.50,
    Mustard: 0.38,
    Potato: 0.60,
  };

  const AGRI_INTEREST_BRACKETS_BY_PURPOSE = {
    Seeds: { min: 7.0, avg: 9.5, max: 13.5 },
    Fertilizer: { min: 7.5, avg: 10.0, max: 14.5 },
    Irrigation: { min: 8.5, avg: 11.5, max: 16.5 },
    Equipment: { min: 9.0, avg: 12.5, max: 18.0 },
    'Crop Protection': { min: 7.0, avg: 10.0, max: 14.0 },
    Livestock: { min: 8.0, avg: 11.0, max: 16.0 },
    'Working Capital': { min: 8.5, avg: 12.0, max: 17.5 },
    Other: { min: 9.0, avg: 12.0, max: 18.0 },
  };

  const FIELD_RANGES = {
    farmer_age: { min: 18, max: 90 },
    farm_experience: { min: 0, max: 60 },
    land_size: { min: 0.5, max: 500 },
    yield_per_acre: { min: 1, max: 120 },
    market_price: { min: 500, max: 15000 },
    seasonal_expense: { min: 0, max: 5000000 },
    existing_debt: { min: 0, max: 50000000 },
    agri_loan_amount: { min: 10000, max: 50000000 },
    agri_tenure_months: { min: 6, max: 84 },
  };

  const REQUIRED_FIELD_IDS = [
    'farmer_age',
    'farm_experience',
    'land_size',
    'harvests_per_year',
    'crop_type',
    'irrigation_type',
    'yield_per_acre',
    'market_price',
    'repayment_history',
    'seasonal_expense',
    'existing_debt',
    'agri_loan_amount',
    'agri_tenure_months',
    'agri_purpose',
  ];

  function getAgriInterestBracket() {
    const purpose = String($('agri_purpose')?.value || 'Seeds');
    return AGRI_INTEREST_BRACKETS_BY_PURPOSE[purpose] || AGRI_INTEREST_BRACKETS_BY_PURPOSE.Seeds;
  }

  function applyPurposeInterestBracket() {
    const rateEl = $('agri_interest_rate');
    const lowEl = $('agri_interest_low');
    const avgEl = $('agri_interest_avg');
    const highEl = $('agri_interest_high');
    const hintEl = $('agri_interest_hint');
    if (!rateEl) return;

    const bracket = getAgriInterestBracket();
    const purpose = String($('agri_purpose')?.value || 'Seeds');
    rateEl.min = String(bracket.min);
    rateEl.max = String(bracket.max);
    rateEl.step = '0.1';

    const current = Number(rateEl.value);
    const next = Number.isFinite(current) ? clamp(current, bracket.min, bracket.max) : bracket.avg;
    rateEl.value = next.toFixed(1);

    if (lowEl) lowEl.textContent = `${bracket.min.toFixed(1)}%`;
    if (avgEl) avgEl.textContent = `${bracket.avg.toFixed(1)}%`;
    if (highEl) highEl.textContent = `${bracket.max.toFixed(1)}%`;
    if (hintEl) hintEl.textContent = `${purpose} bracket: ${bracket.min.toFixed(1)}% - ${bracket.max.toFixed(1)}%`;
  }

  function showValidation(message) {
    const msgEl = $('agriValidationMsg');
    if (!msgEl) return;
    msgEl.textContent = message;
    msgEl.classList.remove('hidden');
  }

  function clearValidation() {
    const msgEl = $('agriValidationMsg');
    if (!msgEl) return;
    msgEl.textContent = '';
    msgEl.classList.add('hidden');
  }

  function validateFarmerInputs(options = {}) {
    const silent = Boolean(options.silent);

    const requiredSelects = ['harvests_per_year', 'crop_type', 'irrigation_type', 'repayment_history', 'agri_purpose'];
    for (const id of requiredSelects) {
      const el = $(id);
      const v = String(el?.value || '').trim();
      if (!v) {
        if (!silent) showValidation('Please select all required farm and loan details before evaluation.');
        return false;
      }
    }

    for (const [id, range] of Object.entries(FIELD_RANGES)) {
      const el = $(id);
      if (!el) continue;
      const raw = String(el.value || '').trim();
      if (!raw) {
        if (!silent) showValidation('Please fill all required numeric fields before evaluation.');
        return false;
      }
      const num = Number(raw);
      if (!Number.isFinite(num) || num < range.min || num > range.max) {
        if (!silent) showValidation(`Please enter valid values within allowed limits. (${id}: ${range.min} to ${range.max})`);
        return false;
      }
    }

    const age = Number($('farmer_age')?.value || 0);
    const exp = Number($('farm_experience')?.value || 0);
    if (exp > Math.max(0, age - 12)) {
      if (!silent) showValidation('Farming experience cannot exceed realistic age-based limits.');
      return false;
    }

    clearValidation();
    return true;
  }

  function getFilledRequiredCount() {
    return REQUIRED_FIELD_IDS.reduce((count, id) => {
      const el = $(id);
      if (!el) return count;
      const v = String(el.value || '').trim();
      return count + (v ? 1 : 0);
    }, 0);
  }

  function updateInputStatusUI() {
    const total = REQUIRED_FIELD_IDS.length;
    const filled = getFilledRequiredCount();
    const ready = filled === total;

    const statusEl = $('agri_input_status');
    if (statusEl) {
      statusEl.textContent = ready
        ? `Input Check: Ready (${filled}/${total})`
        : `Input Check: ${filled}/${total} fields complete`;
      statusEl.className = ready
        ? 'inline-flex items-center rounded-full bg-emerald-50 px-3 py-1 text-[11px] font-semibold text-emerald-800 ring-1 ring-inset ring-emerald-200'
        : 'inline-flex items-center rounded-full bg-amber-50 px-3 py-1 text-[11px] font-semibold text-amber-800 ring-1 ring-inset ring-amber-200';
    }

    const btn = $('evaluateAgriLoanBtn');
    if (btn) {
      btn.disabled = !ready;
      btn.classList.toggle('opacity-60', !ready);
      btn.classList.toggle('cursor-not-allowed', !ready);
      if (!ready) {
        btn.title = 'Fill all required farmer and loan fields to evaluate.';
      } else {
        btn.removeAttribute('title');
      }
    }
  }

  function resetFarmerOutputUI() {
    const defaults = {
      agri_season_income: '₹—',
      agri_annual_income: '₹—',
      agri_seasonal_emi: '₹—',
      agri_total_repay: '₹—',
      agri_net_disposable: '₹—',
      agri_safe_limit: '₹—',
      agri_score_pct: '—%',
      agri_score_msg: 'Fill inputs and click Evaluate Agri-Loan to view your personalised loan result.',
      agri_insight_risk: 'Farm stability overview will appear here after evaluation.',
      agri_insight_crop: 'Crop recommendations will appear here after evaluation.',
      agri_insight_repay: 'Repayment capacity insights will appear here after evaluation.',
      agri_insight_elig: 'Eligibility summary will appear here after evaluation.',
      agri_insight_ai: 'Farmer-specific suggestions will appear here after evaluation.',
      agri_summary_sub: 'Your seasonal cash-flow and safe limit will appear here after evaluation.',
      agri_last_evaluated: 'Last evaluated: Not yet',
    };

    Object.entries(defaults).forEach(([id, text]) => {
      const el = $(id);
      if (el) el.textContent = text;
    });

    const barEl = $('agri_score_bar');
    if (barEl) barEl.style.width = '0%';

    const aiWrap = $('agri_ai_wrap');
    const aiToggleLabel = $('agri_ai_toggle_label');
    const aiEyeOpen = $('agri_ai_eye_open');
    const aiEyeClosed = $('agri_ai_eye_closed');
    if (aiWrap) aiWrap.classList.add('hidden');
    if (aiToggleLabel) aiToggleLabel.textContent = 'Show';
    if (aiEyeOpen) aiEyeOpen.classList.remove('hidden');
    if (aiEyeClosed) aiEyeClosed.classList.add('hidden');

    const aiPieIncomeEl = $('agri_ai_pie_income');
    const aiPieOutflowEl = $('agri_ai_pie_outflow');
    const aiPieBalanceEl = $('agri_ai_pie_balance');
    if (aiPieIncomeEl) aiPieIncomeEl.textContent = '₹—';
    if (aiPieOutflowEl) aiPieOutflowEl.textContent = '₹—';
    if (aiPieBalanceEl) aiPieBalanceEl.textContent = '₹—';

    if (farmerAiPieChart) {
      farmerAiPieChart.destroy();
      farmerAiPieChart = null;
    }
  }

  function resetFarmerForm() {
    const form = $('farmer-form');
    if (form) form.reset();

    const numericIds = [
      'farmer_age', 'farm_experience', 'land_size', 'yield_per_acre', 'market_price',
      'seasonal_expense', 'existing_debt', 'agri_loan_amount'
    ];
    numericIds.forEach((id) => {
      const el = $(id);
      if (el) el.value = '';
    });

    const tenureEl = $('agri_tenure_months');
    const rateEl = $('agri_interest_rate');
    const purposeEl = $('agri_purpose');
    if (tenureEl) tenureEl.value = '24';
    if (rateEl) rateEl.value = '10';
    if (purposeEl) purposeEl.value = 'Seeds';

    clearValidation();
    updateAgriLabels();
    resetFarmerOutputUI();
    updateInputStatusUI();
    updateLiveMeterPreview();
  }

  function renderScoreUI(scoring, meta) {
    if (!scoring) return;
    const score = Number(scoring.credit_score ?? 0);
    const approvalProbability = Number(scoring.approval_probability ?? 0);
    const recommendation = String(scoring.recommendation || '').trim();

    const pctEl = $('agri_score_pct');
    const barEl = $('agri_score_bar');
    const badgeEl = $('agri_score_badge');
    const msgEl = $('agri_score_msg');

    if (pctEl) pctEl.textContent = `${Math.round(score)}%`;
    if (barEl) barEl.style.width = `${clamp(score, 0, 100)}%`;

    if (badgeEl) {
      badgeEl.textContent = '';
      badgeEl.classList.add('hidden');
    }

    if (msgEl) {
      const approvalPct = `${Math.round(clamp(approvalProbability, 0, 1) * 100)}%`;
      let recommendationText = recommendation || '';
      const lowerText = recommendationText.toLowerCase();
      const hasHarshTerms = lowerText.includes('high-risk') || lowerText.includes('manual review') || lowerText.includes('smaller exposure');

      if (!recommendationText || hasHarshTerms) {
        if (score >= 72) {
          recommendationText = 'Strong eligibility profile based on current farm and repayment inputs.';
        } else if (score >= 45) {
          recommendationText = 'Balanced eligibility profile with scope to improve through cash-flow aligned planning.';
        } else {
          recommendationText = 'Emerging eligibility profile; improving repayment consistency and debt balance can raise this score.';
        }
      }

      msgEl.textContent = `${recommendationText} Approval chance: ${approvalPct}.`;
    }

    const topBadge = $('agri_risk_badge');
    if (topBadge) {
      topBadge.textContent = '';
      topBadge.classList.add('hidden');
    }
  }

  function renderSummaryUI(financials) {
    if (!financials) return;
    const seasonIncomeEl = $('agri_season_income');
    const annualIncomeEl = $('agri_annual_income');
    const seasonalEmiEl = $('agri_seasonal_emi');
    const totalRepayEl = $('agri_total_repay');
    const netDispEl = $('agri_net_disposable');
    const safeLimitEl = $('agri_safe_limit');
    const subEl = $('agri_summary_sub');

    if (seasonIncomeEl) seasonIncomeEl.textContent = inr(financials.seasonal_income);
    if (annualIncomeEl) annualIncomeEl.textContent = inr(financials.annual_income);
    if (seasonalEmiEl) seasonalEmiEl.textContent = inr(financials.seasonal_emi_per_harvest);
    if (totalRepayEl) totalRepayEl.textContent = inr(financials.total_repayment);
    if (netDispEl) netDispEl.textContent = inr(financials.net_disposable_income);
    if (safeLimitEl) safeLimitEl.textContent = inr(financials.recommended_safe_loan_limit);

    if (subEl) {
      subEl.textContent = 'Numbers computed using backend agrifinance engine (seasonal income, EMI, DTI & safe limit).';
    }

    renderFarmerPieChart(financials);
  }

  function renderFarmerPieChart(financials) {
    const aiCanvas = $('agri_ai_pie_chart');
    if (!aiCanvas || typeof Chart === 'undefined') return;

    const annualIncome = Number(financials.annual_income || 0);
    const annualOutflow = Number(financials.total_repayment || 0);
    const annualBalance = Math.max(0, Number(financials.net_disposable_income || 0));

    const data = [
      Math.max(0, annualIncome),
      Math.max(0, annualOutflow),
      annualBalance,
    ];

    const createPieOptions = () => ({
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => `${ctx.label}: ${inr(ctx.raw)}`,
          },
        },
      },
    });

    if (farmerAiPieChart) {
      farmerAiPieChart.destroy();
      farmerAiPieChart = null;
    }
    farmerAiPieChart = new Chart(aiCanvas, {
      type: 'pie',
      data: {
        labels: ['Annual Income', 'Repayment Outflow', 'Disposable Balance'],
        datasets: [{
          data,
          backgroundColor: ['#10b981', '#f59e0b', '#3b82f6'],
          borderColor: ['#ffffff', '#ffffff', '#ffffff'],
          borderWidth: 2,
        }],
      },
      options: createPieOptions(),
    });

    const aiPieIncomeEl = $('agri_ai_pie_income');
    const aiPieOutflowEl = $('agri_ai_pie_outflow');
    const aiPieBalanceEl = $('agri_ai_pie_balance');
    if (aiPieIncomeEl) aiPieIncomeEl.textContent = inr(data[0]);
    if (aiPieOutflowEl) aiPieOutflowEl.textContent = inr(data[1]);
    if (aiPieBalanceEl) aiPieBalanceEl.textContent = inr(data[2]);
  }

  function renderInsightsUI(insights) {
    const riskEl = $('agri_insight_risk');
    const cropEl = $('agri_insight_crop');
    const repayEl = $('agri_insight_repay');
    const eligEl = $('agri_insight_elig');
    const aiEl = $('agri_insight_ai');

    if (riskEl && insights.risk_assessment) riskEl.textContent = insights.risk_assessment;
    if (cropEl && insights.crop_recommendation) cropEl.textContent = insights.crop_recommendation;
    if (repayEl && insights.repayment_capacity) repayEl.textContent = insights.repayment_capacity;
    if (eligEl && insights.eligibility_summary) eligEl.textContent = insights.eligibility_summary;
    if (aiEl && insights.ai_suggestion) {
      const text = String(insights.ai_suggestion || '').trim();
      const lines = text.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
      const bulletLines = lines.filter(l => l.startsWith('- ') || l.startsWith('• '));
      if (bulletLines.length >= 2) {
        const items = bulletLines.map(l => l.replace(/^[-•]\s+/, ''));
        aiEl.innerHTML = '<ul class="list-disc space-y-1 pl-5">' + items.map(i => `<li>${escapeHtml(i)}</li>`).join('') + '</ul>';
      } else {
        aiEl.textContent = text;
      }

      const aiWrap = $('agri_ai_wrap');
      const aiToggleLabel = $('agri_ai_toggle_label');
      const aiEyeOpen = $('agri_ai_eye_open');
      const aiEyeClosed = $('agri_ai_eye_closed');
      if (aiWrap) aiWrap.classList.add('hidden');
      if (aiToggleLabel) aiToggleLabel.textContent = 'Show';
      if (aiEyeOpen) aiEyeOpen.classList.remove('hidden');
      if (aiEyeClosed) aiEyeClosed.classList.add('hidden');
    }
  }

  function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = String(text ?? '');
    return div.innerHTML;
  }

  function collectInputs() {
    const land = clamp($('land_size')?.value, FIELD_RANGES.land_size.min, FIELD_RANGES.land_size.max);
    const yieldPerAcre = clamp($('yield_per_acre')?.value, FIELD_RANGES.yield_per_acre.min, FIELD_RANGES.yield_per_acre.max);
    const price = clamp($('market_price')?.value, FIELD_RANGES.market_price.min, FIELD_RANGES.market_price.max);
    const harvests = clamp($('harvests_per_year')?.value, 1, 3);

    const seasonalIncome = land * yieldPerAcre * price;
    const annualIncome = seasonalIncome * harvests;

    const seasonalExpense = clamp($('seasonal_expense')?.value, FIELD_RANGES.seasonal_expense.min, FIELD_RANGES.seasonal_expense.max);
    const existingDebt = clamp($('existing_debt')?.value, FIELD_RANGES.existing_debt.min, FIELD_RANGES.existing_debt.max);

    const loanAmount = clamp($('agri_loan_amount')?.value, FIELD_RANGES.agri_loan_amount.min, FIELD_RANGES.agri_loan_amount.max);
    const bracket = getAgriInterestBracket();
    const apr = clamp($('agri_interest_rate')?.value, bracket.min, bracket.max);
    const tenureMonths = clamp($('agri_tenure_months')?.value, FIELD_RANGES.agri_tenure_months.min, FIELD_RANGES.agri_tenure_months.max);
    const purpose = String($('agri_purpose')?.value || 'Seeds');

    const emi = calculateEMI(loanAmount, tenureMonths, apr);
    const monthlyEmi = emi ? emi.emi : 0;
    const totalRepay = emi ? emi.total : 0;

    const seasonalEmi = harvests > 0 ? (monthlyEmi * 12) / harvests : monthlyEmi * 12;
    const netDisposable = annualIncome - (seasonalExpense * harvests) - existingDebt;

    const ctx = {
      farmer_age: clamp($('farmer_age')?.value, 18, 90),
      farm_experience: clamp($('farm_experience')?.value, 0, 60),
      land_size: land,
      crop_type: String($('crop_type')?.value || 'Wheat'),
      irrigation_type: String($('irrigation_type')?.value || 'Irrigated'),
      harvests_per_year: harvests,
      yield_per_acre: yieldPerAcre,
      market_price: price,
      district: String($('district')?.value || ''),
      soil_quality: String($('soil_quality')?.value || ''),
      repayment_history: String($('repayment_history')?.value || 'Average'),
      govt_scheme: false,
      secondary_income: false,
      seasonal_expense: seasonalExpense,
      existing_debt: existingDebt,
      loan_amount: loanAmount,
      interest_rate: apr,
      tenure_months: tenureMonths,
      purpose,
      seasonal_income: seasonalIncome,
      annual_income: annualIncome,
      monthly_emi: monthlyEmi,
      seasonal_emi: seasonalEmi,
      total_repayment: totalRepay,
      net_disposable: netDisposable,
    };

    return ctx;
  }

  function estimateLiveCreditScore(ctx) {
    const irrigation = String(ctx.irrigation_type || '').trim().toLowerCase();
    const irrigationMap = {
      drip: 1.0,
      irrigated: 0.9,
      canal: 0.8,
      'rain-fed': 0.45,
      'rain fed': 0.45,
      rainfed: 0.45,
    };
    const irrigationScore = irrigationMap[irrigation] ?? 0.7;

    const repayment = String(ctx.repayment_history || '').trim().toLowerCase();
    const repayMap = { good: 1.0, average: 0.65, poor: 0.30 };
    const repaymentScore = repayMap[repayment] ?? 0.6;

    const expScore = clamp(Number(ctx.farm_experience || 0) / 18.0, 0, 1);

    const harvestsPerYear = clamp(Number(ctx.harvests_per_year || 1), 1, 3);
    const harvestsScore = (harvestsPerYear - 1) / 2;

    const soil = String(ctx.soil_quality || '').trim().toLowerCase();
    const soilMap = { low: 0.35, medium: 0.70, high: 1.0 };
    const soilScore = soilMap[soil] ?? 0.65;

    const crop = String(ctx.crop_type || 'Wheat').trim();
    const cropRisk = CROP_RISK[crop] ?? 0.40;
    const cropScore = 1 - cropRisk;

    const annualIncome = Number(ctx.annual_income || 0);
    const existingDebt = Number(ctx.existing_debt || 0);
    const loanAmount = Number(ctx.loan_amount || 0);
    const totalDebt = Math.max(0, existingDebt + loanAmount);
    const rawDti = annualIncome > 0 ? (totalDebt / annualIncome) : 10;
    const dtiScore = 1 - clamp((rawDti - 0.35) / (1.2 - 0.35), 0, 1);

    const weights = {
      irrigation: 16,
      repayment: 18,
      dti: 18,
      experience: 10,
      harvests: 8,
      soil: 10,
      scheme: 6,
      secondary: 6,
      crop: 8,
    };

    const score =
      (weights.irrigation * irrigationScore) +
      (weights.repayment * repaymentScore) +
      (weights.dti * dtiScore) +
      (weights.experience * expScore) +
      (weights.harvests * harvestsScore) +
      (weights.soil * soilScore) +
      (weights.scheme * 0) +
      (weights.secondary * 0) +
      (weights.crop * cropScore);

    return clamp(score, 0, 100);
  }

  function estimateLiveApprovalProbability(score) {
    const safeScore = clamp(score, 0, 100);
    if (safeScore >= 72) {
      return clamp(0.78 + ((safeScore - 72) / 100) * 0.22, 0, 1);
    }
    if (safeScore >= 45) {
      return clamp(0.50 + ((safeScore - 45) / 100) * 0.28, 0, 1);
    }
    return clamp(0.22 + (safeScore / 100) * 0.27, 0, 1);
  }

  function updateLiveMeterPreview() {
    const pctEl = $('agri_score_pct');
    const barEl = $('agri_score_bar');
    const msgEl = $('agri_score_msg');
    if (!pctEl || !barEl || !msgEl) return;

    const isReady = validateFarmerInputs({ silent: true });
    if (!isReady) {
      pctEl.textContent = '—%';
      barEl.style.width = '0%';
      msgEl.textContent = 'Live preview starts after all required fields are filled. Click Evaluate Agri-Loan for the final result.';
      return;
    }

    const ctx = collectInputs();
    const liveScore = estimateLiveCreditScore(ctx);
    pctEl.textContent = `${Math.round(liveScore)}%`;
    barEl.style.width = `${Math.round(liveScore)}%`;
    const liveApprovalPct = Math.round(estimateLiveApprovalProbability(liveScore) * 100);
    msgEl.textContent = `Live preview based on your inputs. Estimated approval chance: ${liveApprovalPct}%. Click Evaluate Agri-Loan for final backend result.`;
  }

  function updateAgriLabels() {
    applyPurposeInterestBracket();
    const apr = Number($('agri_interest_rate')?.value || 10);
    const tenure = Number($('agri_tenure_months')?.value || 24);
    const aprLabel = $('agri_interest_label');
    const tenureLabel = $('agri_tenure_label');
    if (aprLabel) aprLabel.textContent = `${apr.toFixed(1)}%`;
    if (tenureLabel) tenureLabel.textContent = `${Math.round(tenure)} months`;
  }

  async function evaluate(options = {}) {
    const silent = Boolean(options.silent);
    updateAgriLabels();
    if (!validateFarmerInputs({ silent })) return;
    const ctx = collectInputs();

    const btn = $('evaluateAgriLoanBtn');
    if (btn && !silent) {
      btn.disabled = true;
      btn.textContent = 'Evaluating...';
      btn.classList.add('opacity-80', 'cursor-wait');
    }

    try {
      const response = await fetch('/api/farmer/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(ctx),
      });

      const data = await response.json();
      if (!data || !data.ok) {
        throw new Error(data && data.error ? String(data.error) : 'Agri-Loan evaluation failed.');
      }

      const financials = data.financials || {};
      const scoring = data.scoring || {};
      const insights = data.insights || {};
      const meta = data.meta || {};

      renderSummaryUI(financials);
      renderScoreUI(scoring, meta);
      renderInsightsUI(insights);

      const stampEl = $('agri_last_evaluated');
      if (stampEl) {
        const t = new Date();
        stampEl.textContent = `Last evaluated: ${t.toLocaleString('en-IN')}`;
      }
    } catch (err) {
      console.error('Farmer evaluation error:', err);
      if (!silent) showValidation('Evaluation is taking longer than expected. Please try once more.');
    } finally {
      if (btn && !silent) {
        btn.disabled = false;
        btn.textContent = 'Evaluate Agri-Loan';
        btn.classList.remove('opacity-80', 'cursor-wait');
      }

      updateInputStatusUI();
    }
  }

  // Mode switching (smooth)
  function setMode(mode) {
    const standardPanel = $('standardModePanel');
    const farmerPanel = $('farmerModePanel');
    const btnStandard = $('modeStandardBtn');
    const btnFarmer = $('modeFarmerBtn');

    const m = mode === MODE_FARMER ? MODE_FARMER : MODE_STANDARD;
    try { localStorage.setItem(STORAGE_KEY, m); } catch {}

    if (btnStandard) btnStandard.setAttribute('aria-pressed', String(m === MODE_STANDARD));
    if (btnFarmer) btnFarmer.setAttribute('aria-pressed', String(m === MODE_FARMER));

    if (standardPanel) {
      standardPanel.classList.toggle('is-active', m === MODE_STANDARD);
      standardPanel.classList.toggle('is-inactive', m !== MODE_STANDARD);
    }
    if (farmerPanel) {
      farmerPanel.classList.toggle('is-active', m === MODE_FARMER);
      farmerPanel.classList.toggle('is-inactive', m !== MODE_FARMER);
    }

    if (m === MODE_FARMER) {
      updateInputStatusUI();
    }
  }

  function init() {
    // Live label updates
    const aprEl = $('agri_interest_rate');
    const tenureEl = $('agri_tenure_months');
    if (aprEl) aprEl.addEventListener('input', updateAgriLabels);
    if (tenureEl) tenureEl.addEventListener('input', updateAgriLabels);
    $('agri_purpose')?.addEventListener('change', updateAgriLabels);
    updateAgriLabels();

    // CTA
    const btn = $('evaluateAgriLoanBtn');
    if (btn) btn.addEventListener('click', () => evaluate({ silent: false }));

    const resetBtn = $('resetAgriFormBtn');
    if (resetBtn) resetBtn.addEventListener('click', resetFarmerForm);

    const aiToggle = $('agri_ai_toggle');
    if (aiToggle) {
      aiToggle.addEventListener('click', () => {
        const aiWrap = $('agri_ai_wrap');
        const aiToggleLabel = $('agri_ai_toggle_label');
        const aiEyeOpen = $('agri_ai_eye_open');
        const aiEyeClosed = $('agri_ai_eye_closed');
        if (!aiWrap) return;
        const hidden = aiWrap.classList.contains('hidden');
        aiWrap.classList.toggle('hidden', !hidden);
        if (aiToggleLabel) aiToggleLabel.textContent = hidden ? 'Hide' : 'Show';
        if (aiEyeOpen) aiEyeOpen.classList.toggle('hidden', hidden);
        if (aiEyeClosed) aiEyeClosed.classList.toggle('hidden', !hidden);
        aiToggle.title = hidden ? 'Hide AI suggestion' : 'Show AI suggestion';
      });
    }

    // Keep prediction manual: update readiness only, no auto-evaluate.
    const previewInputs = [
      'land_size', 'yield_per_acre', 'market_price', 'harvests_per_year',
      'seasonal_expense', 'existing_debt', 'agri_loan_amount', 'agri_interest_rate',
      'agri_tenure_months', 'crop_type', 'irrigation_type', 'repayment_history', 'agri_purpose',
      'farm_experience', 'farmer_age',
    ].map($).filter(Boolean);
    previewInputs.forEach((el) => {
      el.addEventListener('input', () => {
        updateInputStatusUI();
        updateLiveMeterPreview();
      });
      el.addEventListener('change', () => {
        updateInputStatusUI();
        updateLiveMeterPreview();
      });
    });

    // Mode switch buttons
    $('modeStandardBtn')?.addEventListener('click', () => setMode(MODE_STANDARD));
    $('modeFarmerBtn')?.addEventListener('click', () => setMode(MODE_FARMER));
    $('farmerBackToStandardBtn')?.addEventListener('click', () => setMode(MODE_STANDARD));

    // Restore mode
    let stored = MODE_STANDARD;
    try {
      const v = localStorage.getItem(STORAGE_KEY);
      if (v === MODE_FARMER || v === MODE_STANDARD) stored = v;
    } catch {}
    resetFarmerOutputUI();
    updateInputStatusUI();
    updateLiveMeterPreview();
    setMode(stored);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();

