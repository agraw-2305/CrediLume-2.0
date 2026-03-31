// CrediLume EMI Calculator - Clean Implementation
(function() {
  'use strict';
  
  console.log('CrediLume Calculator v2 loaded');

  // Fixed currency configuration (INR only)
  let currentCurrency = 'INR';
  let currentLocale = 'en-IN';
  let currentSymbol = '₹';
  
  // Currency-specific amount presets
  const currencyPresets = {
    INR: [100000, 500000, 1000000, 2500000, 5000000]
  };

  // Dynamic formatters
  let fmt = new Intl.NumberFormat(currentLocale, { maximumFractionDigits: 0 });
  let currency = new Intl.NumberFormat(currentLocale, { style: 'currency', currency: currentCurrency, maximumFractionDigits: 0 });

  // Calculation limits (tune these if you want)
  // NOTE: JS numbers cannot precisely represent integers > Number.MAX_SAFE_INTEGER
  const MAX_PRINCIPAL_DEFAULT = Number.MAX_SAFE_INTEGER;
  const MAX_PRINCIPAL_BY_CURRENCY = {
    // Example overrides (optional):
    // INR: 1000000000000000, // 1,000,000 Cr
  };

  function updateFormatters() {
    fmt = new Intl.NumberFormat(currentLocale, { maximumFractionDigits: 0 });
    currency = new Intl.NumberFormat(currentLocale, { style: 'currency', currency: currentCurrency, maximumFractionDigits: 0 });
  }

  function getMaxPrincipal() {
    const byCurrency = MAX_PRINCIPAL_BY_CURRENCY[currentCurrency];
    const max = typeof byCurrency === 'number' ? byCurrency : MAX_PRINCIPAL_DEFAULT;
    return Math.min(max, Number.MAX_SAFE_INTEGER);
  }

  function symbolPrefix() {
    const sym = String(currentSymbol || '').trim();
    if (!sym) return '';
    // Add a space for alphabetic symbols like "Rp", "RM", "Fr", "kr".
    const alphaLike = /^[A-Za-z]{1,4}$/.test(sym) || (/[A-Za-z]/.test(sym) && !/[$€£¥₹₩฿₱]/.test(sym));
    return alphaLike ? (sym + ' ') : sym;
  }

  function formatCompactValue(value) {
    const abs = Math.abs(value);
    const prefix = symbolPrefix();

    if (currentCurrency === 'JPY' || currentCurrency === 'KRW') {
      if (abs >= 100000000) return prefix + (value / 100000000).toFixed(abs >= 1000000000 ? 0 : 1) + '億';
      if (abs >= 10000) return prefix + (value / 10000).toFixed(abs >= 100000 ? 0 : 1) + '万';
      return currency.format(value);
    }

    if (currentCurrency === 'INR') {
      if (abs >= 10000000) return '₹' + (value / 10000000).toFixed(abs >= 100000000 ? 0 : 1) + 'Cr';
      if (abs >= 100000) return '₹' + (value / 100000).toFixed(abs >= 1000000 ? 0 : 1) + 'L';
      return currency.format(value);
    }

    if (abs >= 1e12) return prefix + (value / 1e12).toFixed(abs >= 1e13 ? 0 : 1) + 'T';
    if (abs >= 1e9) return prefix + (value / 1e9).toFixed(abs >= 1e10 ? 0 : 1) + 'B';
    if (abs >= 1e6) return prefix + (value / 1e6).toFixed(abs >= 1e7 ? 0 : 1) + 'M';
    if (abs >= 1e3) return prefix + (value / 1e3).toFixed(abs >= 1e4 ? 0 : 1) + 'K';
    return currency.format(value);
  }

  function formatCurrencyAdaptive(value, maxLen = 18) {
    if (!Number.isFinite(value)) return '—';
    const full = currency.format(value);
    if (full.length <= maxLen) return full;
    return formatCompactValue(value);
  }

  function fitEmiText(displayText) {
    if (!monthlyPaymentEl) return;
    const len = String(displayText || '').length;
    // Soft scaling: keep it big for normal values, shrink for long strings.
    let rem = 3.0;
    if (len > 18) rem = 2.6;
    if (len > 24) rem = 2.2;
    if (len > 30) rem = 1.9;
    if (len > 36) rem = 1.6;
    monthlyPaymentEl.style.fontSize = rem + 'rem';
    monthlyPaymentEl.style.lineHeight = '1.05';
  }

  function formatCompact(value) {
    if (currentCurrency === 'JPY' || currentCurrency === 'KRW') {
      if (value >= 100000000) return currentSymbol + (value / 100000000).toFixed(0) + '億';
      if (value >= 10000) return currentSymbol + (value / 10000).toFixed(0) + '万';
      return currentSymbol + fmt.format(value);
    }
    if (currentCurrency === 'INR') {
      if (value >= 10000000) return '₹' + (value / 10000000).toFixed(1) + 'Cr';
      if (value >= 100000) return '₹' + (value / 100000).toFixed(0) + 'L';
      return '₹' + fmt.format(value);
    }
    if (value >= 1000000000000) return symbolPrefix() + (value / 1000000000000).toFixed(1) + 'T';
    if (value >= 1000000000) return symbolPrefix() + (value / 1000000000).toFixed(1) + 'B';
    if (value >= 1000000) return symbolPrefix() + (value / 1000000).toFixed(1) + 'M';
    if (value >= 1000) return symbolPrefix() + (value / 1000).toFixed(0) + 'K';
    return currentSymbol + fmt.format(value);
  }

  // DOM Elements
  const $ = (id) => document.getElementById(id);
  
  const loanAmountEl = $('loan_amount');
  const tenureMonthsEl = $('tenure_months');
  const tenureLabelEl = $('tenureLabel');
  const tenureTypedEl = $('tenure_typed');
  const tenureUnitSelectEl = $('tenure_unit_select');
  const interestRateEl = $('interest_rate');
  const interestRateLabelEl = $('interest_rate_label');
  const interestLowLabelEl = $('interest_low_label');
  const interestAvgLabelEl = $('interest_avg_label');
  const interestHighLabelEl = $('interest_high_label');
  const interestBracketHintEl = $('interestBracketHint');
  
  const monthlyPaymentEl = $('monthly_payment');
  const principalTotalEl = $('principal_total');
  const interestTotalEl = $('interest_total');
  const totalCostEl = $('total_cost');
  const interestPctEl = $('interest_pct');
  const interestSummaryLineEl = $('interestSummaryLine');
  const chartHintEl = $('chartHint');
  const chartPrincipalAmountEl = $('chartPrincipalAmount');
  const chartInterestAmountEl = $('chartInterestAmount');
  
  const affordabilityTextEl = $('affordabilityText');
  const affordMeterFillEl = $('affordMeterFill');
  const affordMeterLabelEl = $('affordMeterLabel');
  const affordSafeEmiEl = $('affordSafeEmi');

  const emiMonthlySummaryEl = $('emiMonthlySummary');
  
  const aiSavingsLineEl = $('aiSavingsLine');
  const aiAffordLineEl = $('aiAffordLine');
  const aiNextStepsEl = $('aiNextSteps');
  
  const stressRateEl = $('stress_rate');
  const stressLabelEl = $('stressLabel');
  const stressResultEl = $('stressResult');
  
  const amortKeyBodyEl = $('amortKeyBody');
  const amortKeyHintEl = $('amortKeyHint');
  
  const incomeEl = $('income_annum');
  const loanTypeEl = $('loan_type');
  const applicantProfileEl = $('applicant_profile');
  const loanFormEl = $('loan-form');
  const submitBtnEl = $('submitBtn');

  const baseInterestRateBrackets = {
    personal: { min: 10.0, avg: 14.0, max: 24.0 },
    home: { min: 7.0, avg: 8.5, max: 11.5 },
    education: { min: 8.0, avg: 10.5, max: 14.0 },
    business: { min: 11.0, avg: 14.5, max: 20.0 }
  };

  const profileRateAdjustments = {
    salaried: { personal: -0.4, home: -0.3, education: 0.0, business: 0.4 },
    self_employed: { personal: 0.8, home: 0.5, education: 0.4, business: 0.8 },
    business_owner: { personal: 0.5, home: 0.4, education: 0.2, business: -0.2 },
    student: { personal: 1.2, home: 1.0, education: -0.8, business: 1.2 }
  };

  function getActiveInterestBracket() {
    const loanType = loanTypeEl && loanTypeEl.value ? loanTypeEl.value : 'personal';
    const profile = applicantProfileEl && applicantProfileEl.value ? applicantProfileEl.value : 'salaried';

    const base = baseInterestRateBrackets[loanType] || baseInterestRateBrackets.personal;
    const adjustmentMap = profileRateAdjustments[profile] || profileRateAdjustments.salaried;
    const delta = Number(adjustmentMap[loanType]) || 0;

    const min = Math.max(1.0, base.min + delta);
    const max = Math.min(30.0, base.max + delta);
    const avg = Math.min(max, Math.max(min, base.avg + delta));

    return {
      min,
      avg,
      max,
      loanType,
      profile
    };
  }

  function applyInterestRateBracket() {
    if (!interestRateEl) return;

    const bracket = getActiveInterestBracket();
    interestRateEl.min = String(bracket.min);
    interestRateEl.max = String(bracket.max);
    interestRateEl.step = '0.1';

    const current = parseFloat(interestRateEl.value);
    const fallback = bracket.avg;
    const clamped = Math.min(bracket.max, Math.max(bracket.min, Number.isFinite(current) ? current : fallback));
    interestRateEl.value = clamped.toFixed(1);

    if (interestLowLabelEl) interestLowLabelEl.textContent = bracket.min.toFixed(1) + '%';
    if (interestAvgLabelEl) interestAvgLabelEl.textContent = bracket.avg.toFixed(1) + '%';
    if (interestHighLabelEl) interestHighLabelEl.textContent = bracket.max.toFixed(1) + '%';

    if (interestBracketHintEl) {
      const typeName = loanTypeEl && loanTypeEl.selectedOptions && loanTypeEl.selectedOptions[0]
        ? loanTypeEl.selectedOptions[0].textContent.trim()
        : 'Personal';
      const profileName = applicantProfileEl && applicantProfileEl.selectedOptions && applicantProfileEl.selectedOptions[0]
        ? applicantProfileEl.selectedOptions[0].textContent.trim()
        : 'Salaried';
      interestBracketHintEl.textContent = typeName + ' - ' + profileName + ' bracket: ' + bracket.min.toFixed(1) + '% - ' + bracket.max.toFixed(1) + '%';
    }
  }
  
  const setupPctEl = $('setupPct');

  const eligibilityClientEl = $('eligibilityClient');
  const eligTextEl = $('eligText');
  const eligSubEl = $('eligSub');
  const eligBadgeEl = $('eligBadge');
  const eligScoreEl = $('eligScore');
  const eligScoreBarEl = $('eligScoreBar');
  const eligReasonsEl = $('eligReasons');
  const eligSuggestionsEl = $('eligSuggestions');

  const advancedPanelEl = $('advancedIntelligence');
  const xaiStatusEl = $('xaiStatus');
  const xaiConfidenceNoteEl = $('xaiConfidenceNote');
  const inputCheckBadgeEl = $('inputCheckBadge');
  const guideReasonsEl = $('guideReasons');
  const guideActionsEl = $('guideActions');
  const guideBestChangeEl = $('guideBestChange');
  const whatIfBodyEl = $('whatIfBody');
  const whatIfToggleEl = $('whatIfToggle');
  const planTargetDtiEl = $('planTargetDti');
  const planTargetCreditEl = $('planTargetCredit');
  const planSafeEmiEl = $('planSafeEmi');
  const plan30DaysEl = $('plan30Days');
  const plan60DaysEl = $('plan60Days');
  const plan90DaysEl = $('plan90Days');

  let chart = null;
  let advancedTimer = null;
  let advancedAbortController = null;
  let latestWhatIf = null;
  let showAllWhatIf = false;
  let hasCheckedEligibility = false;

  // EMI Calculation
  function calculateEMI(principal, months, annualRate) {
    if (principal <= 0 || months <= 0) return null;
    
    const monthlyRate = (annualRate / 100) / 12;
    
    let emi;
    if (monthlyRate === 0) {
      emi = principal / months;
    } else {
      const pow = Math.pow(1 + monthlyRate, months);
      emi = principal * (monthlyRate * pow) / (pow - 1);
    }
    
    const totalAmount = emi * months;
    const totalInterest = totalAmount - principal;
    
    return {
      emi: emi,
      totalInterest: totalInterest,
      totalAmount: totalAmount
    };
  }

  // Generate amortization schedule
  function generateSchedule(principal, months, annualRate) {
    if (principal <= 0 || months <= 0) return [];
    
    const monthlyRate = (annualRate / 100) / 12;
    const result = calculateEMI(principal, months, annualRate);
    if (!result) return [];
    
    const emi = result.emi;
    let balance = principal;
    const rows = [];
    
    for (let i = 1; i <= months; i++) {
      const interest = monthlyRate === 0 ? 0 : balance * monthlyRate;
      const principalPaid = emi - interest;
      balance = Math.max(0, balance - principalPaid);
      rows.push({ month: i, emi, principal: principalPaid, interest, balance });
    }
    
    return rows;
  }

  // Update tenure label
  function updateTenureLabel() {
    if (!tenureMonthsEl || !tenureLabelEl) return;
    const months = parseInt(tenureMonthsEl.value) || 120;
    const years = Math.floor(months / 12);
    const rem = months % 12;
    let label = years + (years === 1 ? ' year' : ' years');
    if (rem > 0) label += ' ' + rem + ' months';
    tenureLabelEl.textContent = label + ' / ' + months + ' months';
    
    // Sync typed tenure
    if (tenureTypedEl && tenureUnitSelectEl) {
      const unit = tenureUnitSelectEl.value;
      tenureTypedEl.value = unit === 'years' ? Math.round(months / 12) : months;
    }
  }

  // Update interest rate label
  function updateRateLabel() {
    if (!interestRateEl || !interestRateLabelEl) return;
    const rate = parseFloat(interestRateEl.value) || 10;
    interestRateLabelEl.textContent = rate.toFixed(1) + '%';
  }

  // Update chart
  function updateChart(principal, interest) {
    const ctx = $('breakdownChart');
    if (!ctx) return;
    
    const data = [principal || 0, interest || 0];

    if (chartPrincipalAmountEl) {
      chartPrincipalAmountEl.textContent = formatCurrencyAdaptive(principal || 0, 12);
      chartPrincipalAmountEl.title = currency.format(principal || 0);
    }
    if (chartInterestAmountEl) {
      chartInterestAmountEl.textContent = formatCurrencyAdaptive(interest || 0, 12);
      chartInterestAmountEl.title = currency.format(interest || 0);
    }
    
    if (!chart) {
      chart = new Chart(ctx, {
        type: 'doughnut',
        data: {
          labels: ['Principal', 'Interest'],
          datasets: [{
            data: data,
            backgroundColor: ['#1e3a8a', '#0284c7'],
            borderColor: ['#f8fafc', '#f8fafc'],
            borderWidth: 2,
            hoverOffset: 4,
            spacing: 2
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: true,
          animation: { duration: 500, easing: 'easeOutQuart' },
          cutout: '76%',
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: '#0f172a',
              titleColor: '#e2e8f0',
              bodyColor: '#e2e8f0',
              borderColor: '#334155',
              borderWidth: 1,
              padding: 6,
              caretPadding: 4,
              titleFont: { size: 10, weight: '600' },
              bodyFont: { size: 10 },
              displayColors: false,
              callbacks: {
                title: (items) => {
                  const first = items && items[0] ? items[0] : null;
                  return first ? String(first.label || '') : '';
                },
                label: (c) => {
                  const total = Number((c.dataset.data || []).reduce((a, b) => Number(a) + Number(b), 0)) || 0;
                  const pct = total > 0 ? Math.round((Number(c.raw || 0) / total) * 100) : 0;
                  return formatCompactValue(Number(c.raw || 0)) + ' • ' + pct + '%';
                }
              }
            }
          },
          elements: {
            arc: { borderRadius: 6 }
          }
        }
      });
    } else {
      chart.data.datasets[0].data = data;
      chart.update();
    }
  }

  // Update amortization preview - show first 24 months
  function updateAmortPreview(schedule, principal) {
    if (!amortKeyBodyEl) return;
    amortKeyBodyEl.innerHTML = '';
    
    if (!schedule || schedule.length === 0) {
      if (amortKeyHintEl) amortKeyHintEl.textContent = 'Enter valid loan details to see key moments.';
      return;
    }
    
    if (amortKeyHintEl) amortKeyHintEl.textContent = 'Showing first 24 months of your loan schedule.';
    
    // Show first 24 months (or all if less than 24)
    const monthsToShow = Math.min(24, schedule.length);
    
    for (let i = 0; i < monthsToShow; i++) {
      const row = schedule[i];
      const tr = document.createElement('tr');
      tr.className = i % 2 === 0 ? 'bg-white' : 'bg-slate-50';
      tr.innerHTML = `
        <td class="px-2 py-1.5 text-slate-600 font-medium">${row.month}</td>
        <td class="px-2 py-1.5">${formatCurrencyAdaptive(row.emi, 18)}</td>
        <td class="px-2 py-1.5 text-emerald-600">${formatCurrencyAdaptive(row.principal, 18)}</td>
        <td class="px-2 py-1.5 text-amber-600">${formatCurrencyAdaptive(row.interest, 18)}</td>
        <td class="px-2 py-1.5 font-medium">${formatCurrencyAdaptive(row.balance, 18)}</td>
      `;
      amortKeyBodyEl.appendChild(tr);
    }
  }

  // Main calculate function
  function calculate() {
    console.log('calculate() called');

    const profileLoanOk = checkProfileLoanEligibility(true);
    if (!profileLoanOk) {
      if (monthlyPaymentEl) monthlyPaymentEl.textContent = 'Invalid profile + loan type';
      if (emiMonthlySummaryEl) emiMonthlySummaryEl.textContent = '—';
      fitEmiText(monthlyPaymentEl ? monthlyPaymentEl.textContent : '');
      if (principalTotalEl) principalTotalEl.textContent = '—';
      if (interestTotalEl) interestTotalEl.textContent = '—';
      if (totalCostEl) totalCostEl.textContent = '—';
      if (interestPctEl) interestPctEl.textContent = '—';
      if (interestSummaryLineEl) {
        interestSummaryLineEl.textContent = 'Please correct profile and loan type combination to calculate.';
      }
      if (chartHintEl) chartHintEl.textContent = 'Calculation paused until input combination is valid.';
      updateChart(0, 0);
      updateAmortPreview(null, 0);
      updateAiInsight(null);
      return;
    }
    
    // Get values
    const principal = parseFloat(loanAmountEl?.value) || 0;
    const months = parseInt(tenureMonthsEl?.value) || 120;
    const rate = parseFloat(interestRateEl?.value) || 10;

    // Enforce a max principal (configurable per currency)
    const maxPrincipal = getMaxPrincipal();
    if (principal > maxPrincipal) {
      const maxStr = currency.format(maxPrincipal);
      if (monthlyPaymentEl) monthlyPaymentEl.textContent = 'Max: ' + formatCompactValue(maxPrincipal);
      fitEmiText(monthlyPaymentEl ? monthlyPaymentEl.textContent : '');
      if (principalTotalEl) principalTotalEl.textContent = '≤ ' + formatCompactValue(maxPrincipal);
      if (interestTotalEl) interestTotalEl.textContent = '—';
      if (totalCostEl) totalCostEl.textContent = '—';
      if (interestPctEl) interestPctEl.textContent = '—';
      if (interestSummaryLineEl) interestSummaryLineEl.textContent = 'Please enter a loan amount up to ' + maxStr + ' to calculate accurately.';
      if (chartHintEl) chartHintEl.textContent = 'Loan amount exceeds supported range.';
      updateChart(0, 0);
      updateAmortPreview(null, 0);
      updateAiInsight(null);
      return;
    }
    
    console.log('Values: P=' + principal + ', M=' + months + ', R=' + rate);
    
    // Update labels
    updateTenureLabel();
    updateRateLabel();
    
    // Calculate EMI
    const result = calculateEMI(principal, months, rate);
    
    if (!result || principal <= 0) {
      // Show placeholder text
      if (monthlyPaymentEl) monthlyPaymentEl.textContent = 'Enter loan details to see EMI';
      if (emiMonthlySummaryEl) emiMonthlySummaryEl.textContent = '—';
      if (principalTotalEl) principalTotalEl.textContent = 'Enter amount';
      if (interestTotalEl) interestTotalEl.textContent = 'Enter details';
      if (totalCostEl) totalCostEl.textContent = 'Enter details';
      if (interestPctEl) interestPctEl.textContent = '—';
      if (interestSummaryLineEl) interestSummaryLineEl.textContent = "You'll see totals once inputs are valid.";
      if (chartHintEl) chartHintEl.textContent = 'Enter loan details to see the principal vs interest split.';
      updateChart(0, 0);
      updateAmortPreview(null, 0);
      updateAiInsight(null);
      return;
    }
    
    console.log('EMI calculated:', result.emi);
    
    // Display EMI (and guard against overflow)
    if (!Number.isFinite(result.emi) || !Number.isFinite(result.totalAmount) || !Number.isFinite(result.totalInterest)) {
      if (monthlyPaymentEl) monthlyPaymentEl.textContent = 'Result too large';
      if (emiMonthlySummaryEl) emiMonthlySummaryEl.textContent = 'Result too large';
      fitEmiText(monthlyPaymentEl ? monthlyPaymentEl.textContent : '');
      if (principalTotalEl) principalTotalEl.textContent = currency.format(principal);
      if (interestTotalEl) interestTotalEl.textContent = '—';
      if (totalCostEl) totalCostEl.textContent = '—';
      if (interestPctEl) interestPctEl.textContent = '—';
      if (interestSummaryLineEl) interestSummaryLineEl.textContent = 'Try a smaller loan amount or shorter tenure.';
      if (chartHintEl) chartHintEl.textContent = 'Values overflowed the calculator range.';
      updateChart(0, 0);
      updateAmortPreview(null, 0);
      updateAiInsight(null);
      return;
    }

    if (monthlyPaymentEl) monthlyPaymentEl.textContent = formatCurrencyAdaptive(result.emi, 22);
    if (emiMonthlySummaryEl) emiMonthlySummaryEl.textContent = formatCurrencyAdaptive(result.emi, 22);
    fitEmiText(monthlyPaymentEl ? monthlyPaymentEl.textContent : '');
    if (principalTotalEl) principalTotalEl.textContent = formatCurrencyAdaptive(principal, 18);
    if (interestTotalEl) interestTotalEl.textContent = formatCurrencyAdaptive(result.totalInterest, 18);
    if (totalCostEl) totalCostEl.textContent = formatCurrencyAdaptive(result.totalAmount, 18);
    
    const interestPct = Math.round((result.totalInterest / principal) * 100);
    if (interestPctEl) interestPctEl.textContent = interestPct + '%';
    if (interestSummaryLineEl) interestSummaryLineEl.textContent = 'Total interest: ' + formatCurrencyAdaptive(result.totalInterest, 28) + ' over the full term';
    if (chartHintEl) chartHintEl.textContent = 'Principal vs total interest over the full term.';
    
    // Update chart
    updateChart(principal, result.totalInterest);
    
    // Update amortization
    const schedule = generateSchedule(principal, months, rate);
    updateAmortPreview(schedule, principal);
    
    // Update affordability
    updateAffordability(result.emi);
    
    // Update stress test
    updateStressTest(principal, months, rate, result.emi);
    
    // Update AI insight
    updateAiInsight(result, principal, months, rate);
  }

  // Update affordability meter
  function updateAffordability(emi) {
    const annualIncome = parseFloat(incomeEl?.value) || 0;
    const monthlyIncome = annualIncome / 12;
    
    if (monthlyIncome <= 0) {
      if (affordabilityTextEl) affordabilityTextEl.textContent = 'Add income to see affordability (EMI as % of monthly income).';
      if (affordMeterFillEl) { affordMeterFillEl.style.width = '0%'; affordMeterFillEl.className = 'h-3 w-0 rounded-full bg-gradient-to-r from-emerald-400 to-emerald-500 transition-all duration-500'; }
      if (affordMeterLabelEl) { affordMeterLabelEl.textContent = 'Add income'; affordMeterLabelEl.className = 'rounded-full bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-700 ring-1 ring-inset ring-slate-200'; }
      if (affordSafeEmiEl) affordSafeEmiEl.textContent = 'Add income to estimate safe EMI.';
      return;
    }
    
    const dtiPercent = Math.round((emi / monthlyIncome) * 100);
    
    if (affordabilityTextEl) affordabilityTextEl.textContent = formatCurrencyAdaptive(emi, 22) + '/month ≈ ' + dtiPercent + '% of estimated income';
    
    const width = Math.min(dtiPercent / 60 * 100, 100);
    const isRisky = dtiPercent > 35;
    if (affordMeterFillEl) {
      affordMeterFillEl.className = isRisky
        ? 'h-3 rounded-full bg-gradient-to-r from-red-400 to-red-500 transition-all duration-500'
        : 'h-3 rounded-full bg-gradient-to-r from-emerald-400 to-emerald-500 transition-all duration-500';
      affordMeterFillEl.style.width = width + '%';
    }
    if (affordMeterLabelEl) {
      affordMeterLabelEl.textContent = isRisky ? 'Risky ⚠️' : 'Safe ✅';
      affordMeterLabelEl.className = isRisky
        ? 'rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-700 ring-1 ring-inset ring-red-200'
        : 'rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200';
    }

    const existingEmi = parseFloat($('existing_emi')?.value) || 0;
    const safeLimit = Math.max(0, monthlyIncome * 0.35 - existingEmi);
    if (affordSafeEmiEl) {
      affordSafeEmiEl.textContent = formatCurrencyAdaptive(safeLimit, 24) + '/month max';
    }
  }

  // Update stress test
  function updateStressTest(principal, months, rate, currentEmi) {
    const stressAdd = parseFloat(stressRateEl?.value) || 2;
    if (stressLabelEl) stressLabelEl.textContent = '+' + stressAdd.toFixed(1) + '%';
    
    const stressResult = calculateEMI(principal, months, rate + stressAdd);
    if (stressResult && stressResultEl) {
      const delta = stressResult.emi - currentEmi;
      stressResultEl.textContent = 'If APR rises by ' + stressAdd.toFixed(1) + '%, EMI becomes ~' + formatCurrencyAdaptive(stressResult.emi, 24) + ' (Δ ' + formatCurrencyAdaptive(delta, 24) + ').';
    }
  }

  // Update AI insight
  function updateAiInsight(result, principal, months, rate) {
    if (!result) {
      if (aiSavingsLineEl) aiSavingsLineEl.textContent = 'Enter loan details to estimate savings from tenure/rate changes.';
      if (aiAffordLineEl) aiAffordLineEl.textContent = 'Add income to see whether this EMI looks comfortable.';
      return;
    }
    
    // Savings opportunity - compare with 1 year shorter
    if (months > 12) {
      const shorter = calculateEMI(principal, months - 12, rate);
      if (shorter && aiSavingsLineEl) {
        const savings = result.totalInterest - shorter.totalInterest;
        aiSavingsLineEl.textContent = 'Reducing tenure by 1 year could save about ' + formatCurrencyAdaptive(savings, 26) + ' in interest.';
      }
    }
    
    // Affordability check
    const annualIncome = parseFloat(incomeEl?.value) || 0;
    const monthlyIncome = annualIncome / 12;
    if (monthlyIncome > 0 && aiAffordLineEl) {
      const dti = Math.round((result.emi / monthlyIncome) * 100);
      const band = dti < 25 ? 'comfortable' : (dti < 35 ? 'stretch' : 'risky');
      aiAffordLineEl.textContent = 'This EMI looks ' + band + ' at ~' + dti + '% of monthly income.';
    }
    
    // Next steps
    if (aiNextStepsEl) {
      aiNextStepsEl.innerHTML = '';
      const steps = [
        'Tenure −1 year → Lower total interest.',
        'If you have a bonus, small prepayments early reduce interest the most.',
        'Compare rates from multiple lenders before finalizing.'
      ];
      steps.forEach(text => {
        const li = document.createElement('li');
        li.className = 'flex items-start gap-2';
        li.innerHTML = '<span class="text-sky-500 mt-0.5">•</span><span>' + text + '</span>';
        aiNextStepsEl.appendChild(li);
      });
    }
  }

  function populateList(el, items, emptyText) {
    if (!el) return;
    el.innerHTML = '';
    const values = Array.isArray(items) ? items : [];
    if (!values.length) {
      const li = document.createElement('li');
      li.textContent = emptyText;
      el.appendChild(li);
      return;
    }
    values.forEach(item => {
      const li = document.createElement('li');
      li.textContent = String(item);
      el.appendChild(li);
    });
  }

  function collectAdvancedPayload() {
    return {
      income_annum: parseFloat(incomeEl?.value) || 0,
      loan_amount: parseFloat(loanAmountEl?.value) || 0,
      loan_term: parseInt(tenureMonthsEl?.value) || 120,
      interest_rate: parseFloat(interestRateEl?.value) || 10,
      existing_emi: parseFloat($('existing_emi')?.value) || 0,
      cibil_score: parseFloat($('cibil_score')?.value) || 700,
      loan_type: loanTypeEl?.value || 'personal',
      applicant_profile: $('applicant_profile')?.value || 'salaried',
      applicant_age: parseFloat($('applicant_age')?.value) || 35,
      applicant_gender: $('applicant_gender')?.value || 'male',
      term_unit: tenureUnitSelectEl?.value || 'months',
      loan_term_value: parseFloat(tenureTypedEl?.value) || (parseInt(tenureMonthsEl?.value) || 120)
    };
  }

  function renderEligibility(result) {
    if (!eligibilityClientEl) return;
    eligibilityClientEl.classList.remove('hidden');

    if (eligTextEl) eligTextEl.textContent = result?.prediction_text || 'No decision available.';
    if (eligSubEl) {
      const approvalPct = Math.round(Number(result?.approval_probability || 0) * 100);
      const certaintyLabel = String(result?.model_certainty_label || result?.xai?.certainty_label || '');
      eligSubEl.textContent = 'Approval chance: ' + approvalPct + '%' + (certaintyLabel ? ' • Confidence: ' + certaintyLabel : '') + ' • No hard credit pull.';
    }

    const isApproved = String(result?.prediction_text || '').toLowerCase().includes('approved');
    if (eligBadgeEl) {
      eligBadgeEl.textContent = isApproved ? 'Likely approvable' : 'Needs improvement';
      eligBadgeEl.className = isApproved
        ? 'inline-flex w-fit items-center rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200'
        : 'inline-flex w-fit items-center rounded-full bg-red-50 px-3 py-1 text-xs font-medium text-red-700 ring-1 ring-inset ring-red-200';
    }

    const score = Number(result?.health_score || 0);
    let readinessLabel = 'Needs improvement';
    if (score >= 75) readinessLabel = 'Ready';
    else if (score >= 50) readinessLabel = 'Getting closer';

    if (eligScoreEl) eligScoreEl.textContent = score + '/100 (' + readinessLabel + ')';
    if (eligScoreBarEl) {
      eligScoreBarEl.style.width = Math.max(0, Math.min(100, score)) + '%';
      if (score >= 75) eligScoreBarEl.className = 'h-3 rounded-full bg-emerald-500 transition-all duration-500';
      else if (score >= 50) eligScoreBarEl.className = 'h-3 rounded-full bg-amber-400 transition-all duration-500';
      else eligScoreBarEl.className = 'h-3 rounded-full bg-slate-400 transition-all duration-500';
    }

    populateList(eligReasonsEl, result?.reasons || [], 'No major rule-based risk flags.');
    populateList(eligSuggestionsEl, result?.suggestions || [], 'Maintain healthy repayment behavior.');
  }

  function renderXai(xai) {
    if (!xaiStatusEl) return;

    function plainReason(item, kind) {
      const feature = String(item?.feature || 'factor');
      const map = {
        Credit_Score: kind === 'risk' ? 'Credit score needs improvement.' : 'Credit score is supporting approval.',
        dtir1: kind === 'risk' ? 'Debt-to-income ratio is higher than ideal.' : 'Debt-to-income ratio is in a manageable range.',
        loan_amount: kind === 'risk' ? 'Loan amount is slightly high for current income.' : 'Loan amount looks manageable for this profile.',
        income: kind === 'risk' ? 'Income support is weaker than lenders prefer.' : 'Income strength is helping this application.',
        term: kind === 'risk' ? 'Loan tenure may be making the case less attractive.' : 'Loan tenure is helping affordability.',
        age: kind === 'risk' ? 'Age profile may limit lender comfort for this loan.' : 'Age profile is acceptable for this loan.',
        credit_type: kind === 'risk' ? 'Current credit profile needs stronger history.' : 'Credit profile is helping approval.',
        loan_purpose: kind === 'risk' ? 'Loan purpose may be seen as slightly higher risk.' : 'Loan purpose fits this application well.'
      };
      return map[feature] || null;
    }

    if (!xai || !xai.available) {
      xaiStatusEl.textContent = 'Detailed explanation unavailable';
      xaiStatusEl.className = 'inline-flex w-fit items-center rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-700 ring-1 ring-inset ring-amber-200';
      if (xaiConfidenceNoteEl) {
        xaiConfidenceNoteEl.textContent = 'Model confidence is unavailable until detailed analysis is ready.';
      }
      populateList(guideReasonsEl, [], xai?.error || 'Plain-language reasons are currently not available.');
      populateList(guideActionsEl, [], 'Improvement actions will appear after analysis.');
      if (guideBestChangeEl) guideBestChangeEl.textContent = 'No change suggestion is available yet.';
      return;
    }

    const approvalPct = Number(xai.approval_percent || 0);
    const certaintyPct = Number(xai.certainty_percent || xai.confidence_percent || 0);
    const certaintyLabel = String(xai.certainty_label || xai.confidence_label || 'Medium');
    xaiStatusEl.textContent = 'Approval chance: ' + approvalPct + '% • Model confidence: ' + certaintyPct + '% (' + certaintyLabel + ')';
    xaiStatusEl.className = 'inline-flex w-fit items-center rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200';

    if (xaiConfidenceNoteEl) {
      xaiConfidenceNoteEl.textContent = xai.certainty_explanation || xai.confidence_explanation || 'Approval chance shows likelihood of approval, while model confidence shows how strongly the model supports the final direction.';
    }

    const reasons = [];
    (xai.top_risk_factors || []).forEach(item => {
      const line = plainReason(item, 'risk');
      if (line && !reasons.includes(line)) reasons.push(line);
    });
    (xai.top_supporting_factors || []).forEach(item => {
      if (reasons.length >= 3) return;
      const line = plainReason(item, 'support');
      if (line && !reasons.includes(line)) reasons.push(line);
    });

    const actions = (xai.fastest_improvements || [])
      .map(text => String(text || '').trim())
      .filter(Boolean)
      .slice(0, 3)
      .map(text => text.endsWith('.') ? text : text + '.');

    populateList(guideReasonsEl, reasons.slice(0, 3), 'No major reasons found yet.');
    populateList(guideActionsEl, actions, 'No improvement actions generated yet.');
  }

  function renderWhatIfTable() {
    if (!whatIfBodyEl) return;
    whatIfBodyEl.innerHTML = '';

    const scenarios = latestWhatIf?.scenarios || [];
    const visible = showAllWhatIf ? scenarios : scenarios.slice(0, 3);

    if (!visible.length) {
      const tr = document.createElement('tr');
      tr.innerHTML = '<td class="px-3 py-2 text-slate-500" colspan="2">No scenarios generated yet.</td>';
      whatIfBodyEl.appendChild(tr);
    } else {
      visible.forEach(item => {
        const tr = document.createElement('tr');
        const pct = Math.round(Number(item.approval_probability || 0) * 100);
        tr.innerHTML =
          '<td class="px-3 py-2 text-slate-700">' + item.scenario + '</td>' +
          '<td class="px-3 py-2 font-medium text-slate-900">' + pct + '%</td>';
        whatIfBodyEl.appendChild(tr);
      });
    }

    if (whatIfToggleEl) {
      if (scenarios.length > 3) {
        whatIfToggleEl.classList.remove('hidden');
        whatIfToggleEl.textContent = showAllWhatIf ? 'Show fewer scenarios' : 'Show more scenarios';
      } else {
        whatIfToggleEl.classList.add('hidden');
      }
    }
  }

  function renderWhatIf(whatIf) {
    latestWhatIf = whatIf || { scenarios: [] };
    showAllWhatIf = false;
    renderWhatIfTable();

    if (!guideBestChangeEl) return;
    const flip = latestWhatIf?.first_approval_flip;
    const basePct = Math.round(Number(latestWhatIf?.base?.approval_probability || 0) * 100);
    if (!flip) {
      guideBestChangeEl.textContent = 'No stronger change suggestion is available yet. Try adjusting the loan amount or improving credit score.';
      return;
    }

    const newPct = Math.round(Number(flip.approval_probability || 0) * 100);
    guideBestChangeEl.textContent = 'Best improvement: ' + flip.scenario + ' -> approval can rise from ' + basePct + '% to ' + newPct + '%.';
  }

  function renderInputCheckStatus(fraud) {
    if (!inputCheckBadgeEl) return;

    const level = String(fraud?.risk_level || 'low').toLowerCase();
    if (level === 'high' || level === 'medium') {
      inputCheckBadgeEl.textContent = 'Input check: Please review these details ⚠️';
      inputCheckBadgeEl.className = 'inline-flex w-fit items-center rounded-full bg-amber-50 px-3 py-1 text-[11px] font-medium text-amber-800 ring-1 ring-inset ring-amber-200';
    } else {
      inputCheckBadgeEl.textContent = 'Input check: Looks normal ✅';
      inputCheckBadgeEl.className = 'inline-flex w-fit items-center rounded-full bg-emerald-50 px-3 py-1 text-[11px] font-medium text-emerald-800 ring-1 ring-inset ring-emerald-200';
    }
  }

  function renderImprovementPlan(roadmap) {
    const data = roadmap || {};

    const targetDti = Number(data.target_dti_percent || 35);
    const targetCredit = Math.max(700, Number(data.target_credit_score || 700));
    const safeEmi = Number(data.recommended_max_safe_emi || 0);

    if (planTargetDtiEl) {
      planTargetDtiEl.textContent = 'Below ' + targetDti + '%';
    }
    if (planTargetCreditEl) {
      planTargetCreditEl.textContent = targetCredit + '+';
    }
    if (planSafeEmiEl) {
      planSafeEmiEl.textContent = safeEmi > 0
        ? (formatCurrencyAdaptive(safeEmi, 22) + '/month max')
        : 'Waiting for analysis';
    }

    populateList(plan30DaysEl, data.plan_30_days || [], 'No 30-day actions available yet.');
    populateList(plan60DaysEl, data.plan_60_days || [], 'No 60-day actions available yet.');
    populateList(plan90DaysEl, data.plan_90_days || [], 'No 90-day actions available yet.');
  }

  function resetAdvancedPanels() {
    if (eligibilityClientEl) eligibilityClientEl.classList.add('hidden');
    if (advancedPanelEl) advancedPanelEl.classList.remove('hidden');
    if (xaiStatusEl) {
      xaiStatusEl.textContent = 'Add income and loan amount to start analysis';
      xaiStatusEl.className = 'inline-flex w-fit items-center rounded-full bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 ring-1 ring-inset ring-slate-200';
    }
    if (xaiConfidenceNoteEl) {
      xaiConfidenceNoteEl.textContent = 'Approval chance and model confidence will appear after analysis.';
    }
    populateList(guideReasonsEl, [], 'Enter valid inputs to see the top reasons affecting your result.');
    populateList(guideActionsEl, [], 'Enter valid inputs to get the best next actions.');
    if (guideBestChangeEl) guideBestChangeEl.textContent = 'Enter valid inputs to see the most helpful next move.';
    if (inputCheckBadgeEl) {
      inputCheckBadgeEl.textContent = 'Input check: Waiting for analysis';
      inputCheckBadgeEl.className = 'inline-flex w-fit items-center rounded-full bg-slate-50 px-3 py-1 text-[11px] font-medium text-slate-700 ring-1 ring-inset ring-slate-200';
    }
    if (planTargetDtiEl) planTargetDtiEl.textContent = 'Below 35%';
    if (planTargetCreditEl) planTargetCreditEl.textContent = '700+';
    if (planSafeEmiEl) planSafeEmiEl.textContent = 'Waiting for analysis';
    populateList(plan30DaysEl, [], 'Run analysis to get your first 30-day steps.');
    populateList(plan60DaysEl, [], 'Run analysis to get your 60-day milestones.');
    populateList(plan90DaysEl, [], 'Run analysis to get your 90-day readiness plan.');
    latestWhatIf = { scenarios: [] };
    showAllWhatIf = false;
    renderWhatIfTable();
  }

  function setSubmitLoading(isLoading) {
    if (!submitBtnEl) return;
    if (isLoading) {
      submitBtnEl.disabled = true;
      submitBtnEl.textContent = 'Checking...';
      submitBtnEl.classList.add('opacity-80', 'cursor-wait');
    } else {
      submitBtnEl.disabled = false;
      submitBtnEl.textContent = 'Check eligibility';
      submitBtnEl.classList.remove('opacity-80', 'cursor-wait');
    }
  }

  async function fetchAdvancedInsights(options = {}) {
    const force = Boolean(options.force);
    if (force) hasCheckedEligibility = true;
    if (!force && !hasCheckedEligibility) return;

    const profileLoanOk = checkProfileLoanEligibility(force);
    if (!profileLoanOk) {
      if (force && eligibilityClientEl && eligTextEl && eligSubEl) {
        eligibilityClientEl.classList.remove('hidden');
        eligTextEl.textContent = 'Invalid profile and loan type combination.';
        eligSubEl.textContent = 'Choose Education or Personal loan for Student profile.';
      }
      return;
    }

    const payload = collectAdvancedPayload();
    if (payload.loan_amount <= 0 || payload.income_annum <= 0) {
      resetAdvancedPanels();
      if (force && eligibilityClientEl && eligTextEl && eligSubEl) {
        eligibilityClientEl.classList.remove('hidden');
        eligTextEl.textContent = 'Please enter at least Loan Amount and Annual Income.';
        eligSubEl.textContent = 'Then click Check eligibility again.';
      }
      return;
    }

    if (advancedAbortController) {
      advancedAbortController.abort();
    }
    advancedAbortController = new AbortController();
    if (force) setSubmitLoading(true);

    try {
      const response = await fetch('/predict_advanced', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: advancedAbortController.signal
      });

      const data = await response.json();
      if (!data || !data.ok || !data.result) {
        const errorText = data && data.error ? String(data.error) : 'Could not load the smart decision guide.';
        if (force && eligibilityClientEl && eligTextEl && eligSubEl) {
          eligibilityClientEl.classList.remove('hidden');
          eligTextEl.textContent = 'Could not check eligibility right now.';
          eligSubEl.textContent = errorText;
        }
        return;
      }

      if (advancedPanelEl) advancedPanelEl.classList.remove('hidden');
      renderEligibility(data.result);
      renderXai(data.result.xai || {});
      renderWhatIf(data.result.what_if || {});
      renderInputCheckStatus(data.result.fraud_check || {});
      renderImprovementPlan(data.result.roadmap || {});
      if (force && advancedPanelEl) {
        advancedPanelEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    } catch (error) {
      if (error && error.name === 'AbortError') return;
      if (force && eligibilityClientEl && eligTextEl && eligSubEl) {
        eligibilityClientEl.classList.remove('hidden');
        eligTextEl.textContent = 'Could not check eligibility right now.';
        eligSubEl.textContent = 'Please try again in a moment.';
      }
    } finally {
      if (force) setSubmitLoading(false);
    }
  }

  function scheduleAdvancedInsights() {
    if (!hasCheckedEligibility) return;
    if (advancedTimer) {
      clearTimeout(advancedTimer);
    }
    advancedTimer = setTimeout(fetchAdvancedInsights, 450);
  }

  // Persist to localStorage
  function persist() {
    try {
      if (interestRateEl) localStorage.setItem('ft_interest_rate', interestRateEl.value);
      if (tenureMonthsEl) localStorage.setItem('ft_tenure_months', tenureMonthsEl.value);
    } catch(e) {}
  }

  // Restore from localStorage
  function restore() {
    try {
      const savedRate = localStorage.getItem('ft_interest_rate');
      if (savedRate && interestRateEl) interestRateEl.value = savedRate;
      const savedTenure = localStorage.getItem('ft_tenure_months');
      if (savedTenure && tenureMonthsEl) tenureMonthsEl.value = savedTenure;
    } catch(e) {}
  }

  // Age-based loan eligibility
  const ageEligibilityRules = {
    personal: { minAge: 21, maxAge: 60, maxTenureAge: 65 },
    home: { minAge: 21, maxAge: 65, maxTenureAge: 70 },
    education: { minAge: 18, maxAge: 35, maxTenureAge: 45 },
    business: { minAge: 21, maxAge: 65, maxTenureAge: 70 }
  };

  const profileLoanRules = {
    student: {
      disallowed: ['home', 'business'],
      message: 'Student profile is supported for Education and Personal loans. Please change profile or loan type.'
    }
  };

  function checkProfileLoanEligibility(showHint = true) {
    const hintEl = $('profileLoanHint');
    const hintTextEl = $('profileLoanHintText');

    const loanType = loanTypeEl ? String(loanTypeEl.value || 'personal').toLowerCase() : 'personal';
    const profile = applicantProfileEl ? String(applicantProfileEl.value || 'salaried').toLowerCase() : 'salaried';
    const rule = profileLoanRules[profile];
    const invalid = Boolean(rule && Array.isArray(rule.disallowed) && rule.disallowed.includes(loanType));

    if (showHint && hintEl && hintTextEl) {
      if (invalid) {
        hintTextEl.textContent = rule.message;
        hintEl.classList.remove('hidden');
      } else {
        hintEl.classList.add('hidden');
      }
    }

    if (submitBtnEl) {
      submitBtnEl.disabled = invalid;
      submitBtnEl.classList.toggle('opacity-70', invalid);
      submitBtnEl.classList.toggle('cursor-not-allowed', invalid);
      if (invalid) {
        submitBtnEl.title = 'Fix profile and loan type combination to continue.';
      } else {
        submitBtnEl.removeAttribute('title');
      }
    }

    return !invalid;
  }

  function checkAgeEligibility() {
    const ageEl = $('applicant_age');
    const genderEl = $('applicant_gender');
    const loanType = loanTypeEl ? loanTypeEl.value : 'personal';
    const hintEl = $('ageEligibilityHint');
    const hintTextEl = $('ageHintText');
    
    if (!ageEl || !hintEl || !hintTextEl) return;
    
    const age = parseInt(ageEl.value) || 0;
    if (age === 0) {
      hintEl.classList.add('hidden');
      return;
    }

    const rules = ageEligibilityRules[loanType] || ageEligibilityRules.personal;
    const tenureMonths = parseInt(tenureMonthsEl ? tenureMonthsEl.value : 120) || 120;
    const tenureYears = Math.ceil(tenureMonths / 12);
    const ageAtLoanEnd = age + tenureYears;
    
    let messages = [];
    let isEligible = true;
    let hintClass = 'bg-emerald-50 border-emerald-200';
    let textClass = 'text-emerald-800';

    // Check minimum age
    if (age < rules.minAge) {
      isEligible = false;
      messages.push(`⚠️ Minimum age for ${loanType} loan is ${rules.minAge} years. You are ${rules.minAge - age} years below.`);
    }

    // Check maximum age
    if (age > rules.maxAge) {
      isEligible = false;
      messages.push(`⚠️ Maximum age for ${loanType} loan application is ${rules.maxAge} years.`);
    }

    // Check age at loan maturity
    if (ageAtLoanEnd > rules.maxTenureAge) {
      isEligible = false;
      const maxAllowedTenure = rules.maxTenureAge - age;
      messages.push(`⚠️ Your age at loan end (${ageAtLoanEnd}) exceeds ${rules.maxTenureAge}. Max tenure: ${maxAllowedTenure} years.`);
    }

    // Special eligibility tips
    if (isEligible && age >= rules.minAge) {
      if (loanType === 'education' && age <= 25) {
        messages.push(`✅ Great! Students aged 18-25 often qualify for lower interest rates on education loans.`);
      } else if (loanType === 'home' && age >= 25 && age <= 45) {
        messages.push(`✅ Excellent! Ages 25-45 typically get the best home loan terms with maximum tenure.`);
      } else if (loanType === 'personal' && age >= 25 && age <= 55) {
        messages.push(`✅ Good eligibility! You qualify for standard personal loan terms.`);
      } else if (loanType === 'business' && age >= 25) {
        messages.push(`✅ You meet the age criteria. Business loans may require 2+ years of business history.`);
      } else {
        messages.push(`✅ You meet the age criteria for ${loanType} loan.`);
      }
    }

    // Update hint display
    if (!isEligible) {
      hintClass = 'bg-amber-50 border-amber-200';
      textClass = 'text-amber-800';
    }

    hintEl.className = `rounded-lg px-3 py-2 border ${hintClass}`;
    hintTextEl.className = `text-[11px] font-medium ${textClass}`;
    hintTextEl.innerHTML = messages.join('<br>');
    hintEl.classList.remove('hidden');
  }

  // Update progress bar
  function updateProgress() {
    const fields = [loanAmountEl, tenureMonthsEl, incomeEl, $('cibil_score'), loanTypeEl, $('applicant_profile'), $('applicant_age')];
    const filled = fields.filter(el => el && String(el.value || '').trim().length > 0).length;
    const pct = Math.round((filled / fields.length) * 100);
    if (setupPctEl) setupPctEl.textContent = pct + '%';
  }

  // Handle typed tenure
  function handleTypedTenure() {
    if (!tenureTypedEl || !tenureUnitSelectEl || !tenureMonthsEl) return;
    const val = parseFloat(tenureTypedEl.value) || 0;
    const unit = tenureUnitSelectEl.value;
    let months = unit === 'years' ? Math.round(val * 12) : Math.round(val);
    months = Math.max(12, Math.min(360, months));
    tenureMonthsEl.value = months;
    calculate();
  }

  // Expose globally
  window.calculate = calculate;
  window.persist = persist;

  // Currency elements
  const currencySymbolEl = $('currency_symbol');
  const incomeCurrencySymbolEl = $('income_currency_symbol');
  const amountChipsEl = $('amount_chips');

  function initializeFixedCurrency() {
    updateFormatters();

    // Ensure INR symbols in inputs
    if (currencySymbolEl) currencySymbolEl.textContent = currentSymbol;
    if (incomeCurrencySymbolEl) incomeCurrencySymbolEl.textContent = currentSymbol;

    // Apply max to the loan input
    if (loanAmountEl) {
      loanAmountEl.max = String(getMaxPrincipal());
    }

    // Update amount chips
    if (amountChipsEl) {
      const presets = currencyPresets.INR;
      amountChipsEl.innerHTML = presets.map(amount => 
        `<button type="button" data-amount="${amount}" class="chip-btn rounded-full bg-white px-3 py-1.5 text-xs font-medium text-slate-700 ring-1 ring-inset ring-slate-200 transition hover:bg-slate-50">${formatCompact(amount)}</button>`
      ).join('');
      
      // Re-attach click handlers
      amountChipsEl.querySelectorAll('.chip-btn[data-amount]').forEach(btn => {
        btn.addEventListener('click', function() {
          const amount = parseInt(this.getAttribute('data-amount'));
          if (loanAmountEl && amount > 0) {
            loanAmountEl.value = amount;
            persist();
            calculate();
          }
        });
      });
    }

    // Recalculate to update displays
    calculate();
  }

  if (loanFormEl) {
    loanFormEl.addEventListener('submit', async function(e) {
      e.preventDefault();
      await fetchAdvancedInsights({ force: true });
    });
  }

  if (whatIfToggleEl) {
    whatIfToggleEl.addEventListener('click', function() {
      showAllWhatIf = !showAllWhatIf;
      renderWhatIfTable();
    });
  }

  // Event listeners
  if (loanAmountEl) loanAmountEl.addEventListener('input', () => { persist(); calculate(); scheduleAdvancedInsights(); });
  if (tenureMonthsEl) tenureMonthsEl.addEventListener('input', () => { persist(); calculate(); checkAgeEligibility(); scheduleAdvancedInsights(); });
  if (interestRateEl) interestRateEl.addEventListener('input', () => { persist(); calculate(); scheduleAdvancedInsights(); });
  if (incomeEl) incomeEl.addEventListener('input', () => { persist(); calculate(); scheduleAdvancedInsights(); });
  if (stressRateEl) stressRateEl.addEventListener('input', () => { calculate(); scheduleAdvancedInsights(); });
  if (loanTypeEl) loanTypeEl.addEventListener('change', () => { applyInterestRateBracket(); calculate(); checkAgeEligibility(); checkProfileLoanEligibility(true); scheduleAdvancedInsights(); });
  if (applicantProfileEl) applicantProfileEl.addEventListener('change', () => { applyInterestRateBracket(); calculate(); updateProgress(); checkProfileLoanEligibility(true); scheduleAdvancedInsights(); });
  if (tenureTypedEl) tenureTypedEl.addEventListener('input', () => { handleTypedTenure(); scheduleAdvancedInsights(); });
  if (tenureUnitSelectEl) tenureUnitSelectEl.addEventListener('change', () => { handleTypedTenure(); scheduleAdvancedInsights(); });

  // Age and gender listeners
  const ageEl = $('applicant_age');
  const genderEl = $('applicant_gender');
  if (ageEl) ageEl.addEventListener('input', () => { checkAgeEligibility(); updateProgress(); });
  if (ageEl) ageEl.addEventListener('input', scheduleAdvancedInsights);
  if (genderEl) genderEl.addEventListener('change', () => { updateProgress(); scheduleAdvancedInsights(); });

  // Chip buttons
  document.querySelectorAll('.chip-btn[data-amount]').forEach(btn => {
    btn.addEventListener('click', function() {
      const amount = parseInt(this.getAttribute('data-amount'));
      if (loanAmountEl && amount > 0) {
        loanAmountEl.value = amount;
        persist();
        calculate();
      }
    });
  });

  // Initialize
  restore();
  initializeFixedCurrency();
  applyInterestRateBracket();
  updateProgress();
  checkProfileLoanEligibility(false);
  calculate();
  resetAdvancedPanels();
  
  console.log('CrediLume Calculator initialized');
})();
