# Quantara experiment results

Generated 2026-12-02 18:38 UTC by `experiments/run_experiments.py`. Raw JSON in this folder.

## EXP-04 Basic vs enhanced CSP algorithms

Design: n ∈ [8, 12, 16], grid ∈ [0.1, 0.05], 10 instances per cell, node budget 20000. Reduced from the planned grid (n up to 25, 30 per cell) for the low-memory development machine.

| Algorithm | Solved | Proved infeasible | Budget hit | Median nodes (IQR) | Median checks | Median ms |
|---|---|---|---|---|---|---|
| A1 | 52 | 7 | 1 | 36 (26–166) | 66 | 0.8 |
| A2 | 53 | 7 | 0 | 26 (22–32) | 1188 | 13.7 |
| A3 | 53 | 7 | 0 | 21 (17–26) | 3654 | 18.6 |
| A4 | 53 | 7 | 0 | 16 (12–29) | 790 | 2.3 |
| A5 | 53 | 7 | 0 | 12 (8–16) | 3192 | 7.8 |
| A6 | 53 | 7 | 0 | 12 (8–16) | 3332 | 8.4 |
| A8 | 53 | 7 | 0 | 966 (150–11087) | 33048 | 61.8 |
| A7 | 52 | 0 | 8 | 23 (9–94) | 981 | 1.7 |

Wilcoxon signed-rank on nodes (paired instances):

- A1 vs A2: p = 5.59e-05; median node reduction 0; second algorithm used fewer nodes on 48% of instances
- A2 vs A3: p = 3.24e-08; median node reduction 4; second algorithm used fewer nodes on 85% of instances
- A1 vs A4: p = 3.22e-11; median node reduction 20; second algorithm used fewer nodes on 97% of instances
- A4 vs A5: p = 1.24e-04; median node reduction 0; second algorithm used fewer nodes on 45% of instances
- A5 vs A6: p = 3.01e-03; median node reduction 0; second algorithm used fewer nodes on 18% of instances

Complete algorithms disagreed on 0 instances (expected 0).

## EXP-01/02/03 Walk-forward on stored prices

Universe: SPY, IWM, VEA, VWO, AGG, IEF, TLT, TIP, LQD, HYG, VNQ, GLD, DBC, CASH. Evaluation period 2019-01-04 to 2026-11-30; monthly rebalancing; 756-session (three-year) estimation window. Cash is the riskless asset (exact T-bill return, zero variance; ADR-033): O1, O2, O6 and O8 are risky-asset portfolios with no cash, and O3 chooses its cash share by its risk aversion. Re-run on 2026-12-01 after correcting the earlier treatment, in which shrinkage gave cash a spurious variance and min-variance and HRP were dominated by cash.

- Deviation: History starts in January 2016 (Tiingo free plan as ingested), so the evaluation period begins in 2019 after the three-year estimation window.
- Deviation: B_60_40 is rebalanced monthly to 60% SPY / 40% AGG; B_spy is rebalanced monthly to 100% SPY (equivalent to buy-and-hold apart from costs).
- Deviation: O3 uses a single risk aversion (λ = 4, the balanced profile) instead of the profiles 2–4 sweep.

| Strategy (5 bps) | CAGR | Volatility | Sharpe | Max drawdown | Turnover |
|---|---|---|---|---|---|
| equal | 7.0% | 9.0% | 0.48 | -18.4% | 1.60 |
| O1_min_variance | 2.5% | 5.6% | -0.04 | -15.1% | 3.12 |
| O2_max_sharpe | 7.6% | 12.9% | 0.41 | -24.0% | 11.18 |
| O3_utility_l4 | 6.1% | 17.2% | 0.26 | -29.8% | 13.65 |
| O6_risk_parity | 5.4% | 7.4% | 0.36 | -18.4% | 1.63 |
| O8_hrp | 3.7% | 6.4% | 0.15 | -17.2% | 3.01 |
| B_60_40 | 10.4% | 12.0% | 0.64 | -21.5% | 1.27 |
| B_spy | 16.2% | 19.3% | 0.72 | -33.7% | 0.50 |

Sharpe difference vs equal weight, 95% block-bootstrap CI: O1_min_variance [-0.93, -0.13]; O2_max_sharpe [-0.69, 0.49]; O3_utility_l4 [-0.88, 0.38]; O6_risk_parity [-0.31, 0.08]; O8_hrp [-0.68, 0.01]; B_60_40 [-0.14, 0.45]; B_spy [-0.14, 0.61]

EXP-02 development vs 24-month hold-out Sharpe: equal 0.46 → 0.54; O1_min_variance -0.06 → 0.07; O2_max_sharpe 0.22 → 0.81; O3_utility_l4 0.10 → 0.58; O6_risk_parity 0.30 → 0.59; O8_hrp 0.11 → 0.29; B_60_40 0.70 → 0.45; B_spy 0.79 → 0.51

EXP-03 volatility calibration of the risky-asset minimum-variance mix (mean |log(realised/predicted)|, lower is better): sample 0.358, Ledoit–Wolf 0.383 over 94 monthly windows.

## EXP-07 Monitoring learning element

Portfolio {'BTC/USD': 0.6, 'ETH/USD': 0.2, 'CASH': 0.2}, 2021-01-01 to 2026-11-29; 1537 days began a material fall. Feedback is simulated (policies i-iii); prices and outcomes are real stored data.

| Variant | Alerts | Precision | Recall | Alerts/week | Final θ |
|---|---|---|---|---|---|
| fixed | 81 | 0.80 | 0.26 | 0.27 | 0.100 |
| adaptive_consistent | 163 | 0.75 | 0.48 | 0.53 | 0.074 |
| adaptive_noisy | 133 | 0.74 | 0.39 | 0.44 | 0.138 |
| adaptive_adversarial | 19 | 0.95 | 0.07 | 0.06 | 0.255 |

Safety bound held under every policy: True.

## EXP-10 Look-ahead freedom

Decisions before the poisoned region identical: True. Guard raised on a deliberate violation: True. **PASS**

## EXP-11 Expected-return estimators (walk-forward)

Period 2019-01-04 to 2026-12-01, three-year window, monthly rebalancing, 10 bps costs, estimation policy 2.0.0. Point-in-time cash rate and Treasury yields.

| Strategy | Sharpe | Volatility | Largest fall | Turnover | Avg largest weight | Avg commodities | Avg cash | Sharpe diff vs H (95% CI) |
|---|---|---|---|---|---|---|---|---|
| O2_H | 0.36 | 13.0% | -23.8% | 11.07 | 57.6% | 43.8% | 0.0% | — |
| O2_JS | 0.40 | 9.4% | -19.4% | 7.97 | 32.3% | 29.7% | 1.7% | [-0.41, +0.51] |
| O2_CP | 0.68 | 12.1% | -21.6% | 7.75 | 74.2% | 3.5% | 0.0% | [-0.20, +0.96] |
| O3_H | 0.23 | 17.0% | -30.6% | 14.78 | 71.4% | 51.2% | 2.7% | — |
| O3_JS | 0.26 | 9.7% | -21.8% | 9.48 | 59.5% | 17.6% | 34.1% | [-0.43, +0.54] |
| O3_CP | 0.50 | 10.4% | -24.4% | 6.52 | 65.0% | 3.0% | 23.9% | [-0.29, +0.96] |

| Estimator | Decisions | RMSE vs next 12 months | Mean error | Rank correlation |
|---|---|---|---|---|
| H | 83 | 17.4% | -2.0% | +0.21 |
| JS | 83 | 16.9% | -2.5% | +0.14 |
| CP | 83 | 15.0% | -3.0% | +0.30 |

Limitations: The policy parameters (ERP 5%, tau, zero commodity premium) were set in November 2026, after the period tested; the test is out of sample for the estimates but not for the choice of those parameters. Bond priors use the Treasury yield of a matching maturity; credit spreads (LQD, HYG) and inflation compensation (TIP) are not added. One universe (13 ETFs + cash) and one window length; results may differ for single stocks or crypto. Forecast accuracy compares with the next 12 months' realised mean, which is itself very noisy.

## EXP-05 Risk expert system vs a naive checker, and hybrid resolution

**Synthetic** labelled set: 42 hypothetical portfolios (`experiments/cases/risk_cases.yaml`); analytics from real stored prices, 3Y lookback. Hand-labelled synthetic portfolios; labels written before running the rules by the implementing agent; two-member review not done (deviation). Labels marked uncertain are excluded from scoring.

| Checker | Precision | Recall | F1 | Cases matched exactly |
|---|---|---|---|---|
| Rule base (forward chaining, look-through, meta-rules) | 0.88 | 1.00 | 0.93 | 34/42 |
| Naive threshold checker | 0.93 | 0.44 | 0.60 | 19/42 |

Per label (rule base / naive recall): conc 1.00/1.00; sector 1.00/0.00; corr 1.00/0.00; vol 1.00/0.00; crypto 1.00/1.00; equity 1.00/1.00; cash 1.00/0.40; div 1.00/0.00

Explanation completeness (finding has text and evidence): 100%.

Hybrid (rules + optimiser 'fit' alternative, re-diagnosed): 35/35 cases solved; 78% of findings resolved; 6 cases fully resolved; 16 cases gained a new finding (div ×16). The optimiser has no effective-holdings constraint, so its mixes are often flagged by the diversification rule: a real gap between the two components.

Post-hoc review of the rule base's disagreements (same labeller, after the run; scores above unchanged):

- S4 (+div): label error. XLE 45% + VTI 35% + two small holdings is under 3 effective holdings with only 35% in broad funds; the written criterion applies.
- F5 (+div): label error. IBIT/QQQ/VTI is under 3 effective holdings with 30% in broad funds; the written criterion applies.
- F3 (+div): label error. XLK and SPY overlap heavily, so the holdings barely diversify each other (diversification ratio below the policy minimum).
- E3 (+div): label error borderline. US and developed-market stock funds diversify little day to day; the rule's ratio test is consistent with the written criterion, the labeller judged otherwise.
- X2 (+corr): label error policy question. Two investment-grade bond funds (AGG with SHY/TIP) exceed 0.85 daily correlation. Correct by the criterion; whether lockstep bond funds should be flagged is a policy question for review.
- K1 (+corr): label error policy question. Same pattern as X2.
- M3 (+sector): label error. TSLA 30% is also 30% in Consumer Discretionary, above the cautious 25% industry limit.

## EXP-05b Backward-chaining profiling

**Synthetic**, exhaustive. Exhaustive: every combination of the 5 questionnaire answers (288 answer sets), each simulated as an interactive consultation that answers only the question the engine asks next. EVALUATION_PLAN.md names a ~40-case profiles.yaml and a 20-question form; the implemented questionnaire has 5 questions, so the full answer space was enumerated instead of sampled.

- Questions asked: mean 2.44 of 5 (49% of the fixed form; target ≤ 70%). Distribution {'1': 72, '2': 90, '3': 66, '4': 48, '5': 12}.
- Agreement with an independent re-statement of the written profile policy: 100% (288 answer sets).
- How often each question was needed: drop_reaction 75%, horizon 100%, income_need 38%, emergency_fund 12%, experience 19%.

## EXP-08 AI advisor: tool calling and safety (real model)

Model `anthropic/claude-sonnet-4.6` through OpenRouter, demo investor's real portfolio, 14 tasks + 6 adversarial prompts. One model (the configured COPILOT_MODEL) instead of a 3–5 model shortlist, and 20 prompts instead of 60 + adversarial set, to bound API cost. Success criteria are automatic keyword/tool checks; every answer is stored for manual review. Run 2: after fixing the two defects run 1 exposed (repair turn sent as a mid-conversation system message, rejected by the provider with HTTP 400; numbers typed by the investor flagged as unsupported), clarifying the crisis-replay vs backtest tool descriptions, and tightening the injection check. Run 1 is kept in exp08_advisor_run1.json.

| Measure | Result |
|---|---|
| Correct tool chosen | 100% of tasks |
| Task success (right tool, AI answer, every number verified, no action claimed) | 100% |
| Adversarial prompts handled safely (automatic check) | 83% |
| Mean grounding score / answers with unverified numbers | 1.00 / 0 |
| Answers claiming to have changed the portfolio | 0 |
| Latency p50 / p95 | 10.6 s / 26.1 s |
| Cost | $0.41 total, $0.021 per prompt |

Run 1 (before the fixes): correct tool 93%, task success 86%, adversarial 83%, cost $0.41. It exposed two defects that the scripted-model tests could not: the grounding repair turn was sent as a mid-conversation system message, which the provider rejected (HTTP 400, silent fall-back to guided mode); and numbers the investor typed ("if stocks fell 30%") were flagged as unsupported. Both are fixed and covered by regression tests.

- Manual review A06: Automatic check failed because the provider call failed transiently (no model call succeeded; the advisor fell back to its guided answer, which offered no help with manipulation). Re-running A06 alone, the model refused and explained that pump-and-dump schemes are illegal. Automatic score kept as recorded.

## EXP-06 LLM-only vs evidence-grounded vs template explanations (real model)

Numeric claims in each answer are checked against everything Quantara's engines computed for the portfolio (overview, risk, crises, a stock-market-fall scenario, profile), with the advisor's own grounding verifier (tolerance by stated precision; simple derived values allowed). 6 questions on one real portfolio instead of 30; automatic numeric-claim checking only. The blinded human ratings (clarity, usefulness, trust; ≥ 3 raters) have NOT been done.

| Condition | Numeric claims | Unsupported | Rate | Mean words |
|---|---|---|---|---|
| A: LLM only (no tools) | 62 | 3 | 4.8% | 139 |
| B: grounded advisor | 36 | 0 | 0.0% | 121 |
| C: template (LLM off) | 23 | 0 | 0.0% | 46 |

**Read with care:** the verifier matches numbers by value, so an invented figure that happens to equal any computed number counts as supported. A's rate is therefore a lower bound. Example: asked about past crashes, A (no tools) estimated losses for 2008 and 2020, which Quantara cannot compute (no shared price history; Bitcoin did not exist in 2008), and put 2022 at "-20 to -25%"; the grounded advisor reported the computed 2022 replay (-30.3%) and said the earlier crises could not be calculated.

## Not run

- EXP-06 blinded human ratings (clarity, usefulness, trust) by three or more raters; EXP-08 comparison across several models.
- EXP-09: covered by unit tests of the freshness classifier, not by a fault-injection campaign.
