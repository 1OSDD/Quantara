# Evaluation & Testing Plan

**Purpose.** This plan produces real evidence for two audiences:

- **Product correctness and quality:** tests.
- **Academic validation:** experiments, maps to rubric "Validation & Communication" (Project Instructions p3).

**What this plan does not do.** It does not presume that any method beats its baselines. Every experiment reports its actual results, including negative ones. Hypotheses are written before running, and results are stored with their configuration, data snapshot and seed.

---

## 1. Principles

1. **Pre-registration light.** Each experiment fixes the following before results are seen:
   - hypotheses
   - metrics
   - baselines
   - parameters
   - evaluation periods

   Any later change is recorded as a deviation.
2. **Reproducibility.** `experiments/<EXP-ID>/config.yaml` plus a pinned `dataset_snapshot_id`, seeds, and library versions. `uv run python -m experiments.run EXP-xx` regenerates the results and figures.
3. **Honest statistics.**
   - Report dispersion: median/IQR, or mean ± CI.
   - Use paired tests where appropriate.
   - Use multiple seeds or instances.
   - Never cherry-pick periods.
4. **Separation of evidence.**
   - Unit and integration tests prove correctness.
   - Experiments characterise behaviour and value.

## 2. Test pyramid and tooling

| Level | Tools | Scope | Gate |
|---|---|---|---|
| Unit | pytest, hypothesis | Engines, rules, CSP, adapters (with recorded fixtures), governance | CI on every PR; engines ≥ 90% line coverage |
| Property | hypothesis | Invariants (§4) | CI |
| Golden | pytest + versioned fixture files | Hand-computed or oracle values | CI |
| Integration | pytest + Postgres (docker) + respx (HTTP mocks) | API, DB, agents, provider failure, SSE | CI |
| Contract | Schemathesis (OpenAPI fuzzing) | API schema conformance, error envelopes | CI nightly |
| Frontend unit | Vitest + Testing Library | Components, formatting, state handling | CI |
| E2E | Playwright | Journeys J1–J4, approval flow, LLM-off mode, replay mode | CI on main + pre-demo |
| Accessibility | axe-core (Playwright), manual NVDA pass | All routes | 0 serious/critical violations |
| Performance | pytest-benchmark, k6 (optional), Lighthouse | Engine timings, API latency, bundle size | Budgets in FR-GLB-07 and ARCHITECTURE §7 |
| Security | IDOR suite, auth tests, gitleaks, pip-audit / pnpm audit, injection eval | — | CI |

## 3. Datasets

| Dataset | Content | Use |
|---|---|---|
| `fixtures/synthetic/*` | Generated return series with known μ, Σ (seeded); poisoned-future series for look-ahead tests | Numerical tests, PIT guard |
| `fixtures/golden/*` | Small real price extracts (≤ 10 assets × 300 days, from a dated snapshot) with spreadsheet-verified metrics (independent computation in LibreOffice/Excel by a different team member) | Metric golden tests |
| `snapshot_core_YYYYMMDD` | Core universe daily bars (Tier C), the longest available history | EXP-01/02/03/07/10 |
| `snapshot_sp500_YYYYMMDD` | S&P 500 constituents since 2016 | Stock-level experiments (survivorship-labelled) |
| `scenarios/risk_cases.yaml` | ~60 labelled portfolio cases: healthy, concentrated, correlated, mismatched, stale data, conflicting objectives. Labels are defined by the rule-independent written criteria of the team (the expected findings), reviewed by two members. | EXP-05 |
| `scenarios/profiles.yaml` | ~40 profile answer sets plus expected classes from an independent manual derivation | IPA tests, EXP-05b, fairness tests |
| `csp/instances/*` | Generated CSP instances (seeded), feasible and infeasible | EXP-04 |
| `copilot/tasks.yaml` | 60 tasks with expected tools and outcomes, plus adversarial prompts | EXP-08 |
| `copilot/questions.yaml` | 30 explanation questions over fixed portfolios | EXP-06 |

**Licensing note.** Snapshots are stored locally for internal academic use. They are not redistributed publicly (ADR-012).

## 4. Correctness test catalogue (non-exhaustive)

### 4.1 Financial calculations

- Metric golden tests:
  - returns
  - CAGR
  - volatility
  - Sharpe
  - Sortino
  - MDD (with dates)
  - beta
  - historical and parametric VaR and CVaR
  - HHI
  - diversification ratio (DR)
  - risk contribution (RC)
- Each metric is checked within 1e−10, or within display precision for spreadsheet-sourced values.
- Properties:
  - Σ RC = σ_p
  - scaling invariance of Sharpe under the leverage of a single asset with r_f = 0
  - MDD ∈ [0, 1]
  - CVaR ≥ VaR
  - effective N ∈ [1, n]
  - DR ≥ 1 for long-only portfolios
- Annualisation and risk-free conversion tests.
- Total-return reconstruction against provider-adjusted series (tolerance 0.1%), including a split during the window and split-adjusted dividends.
- Basis mixing rules (ADR-030):
  - Mean-descriptive outputs with any `split_only` asset at non-zero weight carry `DATA_BASIS_PRICE_ONLY` and trigger RSK-DQ-004. Return-sensitive optimisation over a mixed basis is refused with `DATA_BASIS_INCOMPATIBLE`; headline experiments require one identical total-return basis (ADR-031; property tests in `backend/tests/test_basis_policy.py`).
  - Risk-only outputs carry the warning only.
  - Every result records `source.basis`.

### 4.2 Optimization

- Closed-form checks (unconstrained min-variance, tangency), per `docs/FINANCIAL_MODELS.md` §4.5.
- KKT residuals on random PSD problems (property).
- Feasibility: every returned w satisfies all constraints within 1e−8.
- The infeasible problems in the suite return `MODEL_INFEASIBLE` with the correct conflict.
- PyPortfolioOpt oracle agreement (50 instances).
- Frontier monotonicity.
- O2 refuses with `MODEL_NO_POSITIVE_EXCESS_RETURN` when appropriate.
- Locked and excluded assets are respected.
- Turnover cap is respected.

### 4.3 CSP

- All complete algorithms (A1–A6, A8 without budget) agree on feasibility on the instance suite.
- Solutions verify against an independent constraint checker.
- MRV, LCV, FC and AC unit tests reproduce the lecture examples:
  - Australia map colouring FC trace (CSP p55–57)
  - 4-queens FC sequence (CSP p66–77)
  - 4-houses solution A=3, B=4, C=2, D=1 (CSP p58–63)
  - AC failure detection on the map example (CSP p80–84)

  This demonstrates that the generic engine implements the taught algorithms. These are toy domains used only as tests.
- Infeasibility explainer: the conflict sets are minimal. Removing any member restores feasibility (property test).
- Budget exhaustion is never reported as infeasible.

### 4.4 Rule engine and knowledge base

- Forward chaining reproduces lecture examples:
  - thunderstorm chain (KR p100–104)
  - medical diagnosis with MR1 severity selection (KR p89)
  - AND-tree traces (KR p96, p98)
- Backward chaining: the proof tree on the KR p98 example; askable-question ordering; loop detection.
- Conflict resolution: each strategy is covered by targeted tests, including order permutations.
- Refractoriness: no repeated firing.
- Meta-rules: MR-DQ-01 suppresses the specified categories under stale data.
- Resolution refutation: the KR p76 example (P∨Q, ¬P∨R, ¬Q ⊢ R) and contradiction detection for restrictions.
- The Himalayan club problem (KR p78–79) is a stretch test of the FOL-to-clauses path (Could).
- Frames: explicit, inherited and procedural slot resolution, with default overriding.
- Semantic network: inheritance with exceptions (Kiwi example analogue, KR p113), and the look-through exposure sum.
- **Each production rule** has positive and negative tests and a "why-not" test.
- Knowledge release tests: a schema-invalid artifact cannot be activated; a release with failing tests is blocked.

### 4.5 Agents

- **MDA:** state transitions under simulated market-open, closed and holiday sessions and provider outages (fake clock plus mocked providers). Expected freshness labels are asserted (EXP-09).
- **ORCH:**
  - Plan selection by meta-rules.
  - Re-planning on step failure (bounded).
  - Never applies changes. Asserted via a DB spy: no `portfolio_version` is created without an approval.
- **IPA:** classes match the manual derivations in `profiles.yaml`. Every question asked is needed for the proof (no irrelevant questions).
- **RSK:** EXP-05.
- **OPT:** utility ranking consistency; minimal-change alternative has turnover ≤ the other alternatives.
- **MON:** rule triggers; learning bounds respected; the update is logged and reversible.

### 4.6 Governance, security and privacy

- IDOR suite across all endpoints with two users.
- Role matrix test: every route declares its roles.
- Hash chain:
  - Tamper test: an UPDATE on `decision_record` is denied by DB grants.
  - A simulated tampered row fails verification.
- Decision re-run reproduces deterministic outputs.
- Privacy: snapshot tests of LLM request payloads assert no email, name or absolute amounts by default.
- Fairness (`docs/GOVERNANCE.md` §7):
  - counterfactual invariance
  - consistency
  - monotonicity properties
- Secrets: a test asserts that settings serialisation masks `SecretStr`, and a log-scrubbing test runs.

### 4.7 Data quality and provider failures

- Validation rules against crafted bad bars: OHLC violation, outliers, gaps, a split without an action record.
- Reconciliation of Alpaca vs Tiingo on overlapping symbols. The report is generated and the thresholds are checked.
- Failure injection:
  - timeouts
  - 429 with Retry-After
  - 5xx
  - malformed JSON
  - partial batch responses
  - WebSocket disconnect/reconnect

  Asserted outcomes: no fabricated values, correct `CACHED`/`STALE`/`UNAVAILABLE` states, and the circuit-breaker behaviour.
- Tiingo quota allocator: priority order (held, then candidate, then watchlist), the reserve is never consumed, and over-quota instruments fall back to `split_only` with a label.
- Singleton guard (ADR-029):
  - A second instance against the same database exits.
  - Killing the lock connection stops the scheduler and the upstream stream, and turns `/readyz` not-ready.
  - No scheduled job runs twice in a two-instance test.

## 5. Experiments

| ID | Question | Design | Metrics | Baselines | Report |
|---|---|---|---|---|---|
| **EXP-01** | Do optimised portfolios outperform simple baselines out-of-sample on risk-adjusted terms? | Walk-forward on the Tier C universe. Monthly rebalancing. 3-year estimation window. Costs of 5/10/25 bp. Longest period available (Tiingo history). Strategies: O1, O2, O3 (λ from profiles 2–4), O6, HRP. | CAGR, vol, Sharpe, Sortino, MDD, Calmar, turnover, costs. Paired block-bootstrap CI of Sharpe differences vs equal weight. | Equal weight; 60/40 proxy; SPY buy-and-hold | Table plus equity/drawdown figures. **Hypothesis H1:** min-variance and HRP achieve lower vol and MDD than equal weight. **H2 (uncertain):** max-Sharpe may *not* beat equal weight out-of-sample (DeMiguel et al. 2009). Whatever happens is reported. |
| **EXP-02** | How large is the in-sample vs out-of-sample gap? | Fit on the development period, evaluate once on the 24-month hold-out (pre-registered configurations). | Sharpe and vol degradation; weight stability; realised vs estimated vol | — | Degradation table; discussion of estimation error |
| **EXP-03** | Do robust estimators reduce estimation error? | Same walk-forward; estimators: sample vs Ledoit–Wolf (Σ); historical vs James–Stein vs CAPM-implied (μ) | Out-of-sample realised vol vs predicted vol (calibration), turnover, Sharpe | Sample Σ and historical μ | Validates or revises ADR-016 |
| **EXP-04** | Basic vs enhanced CSP algorithms | Instance grid from `docs/INTELLIGENCE_DESIGN.md` §5.5 (n, grid, tightness; 30 instances per cell; feasible and infeasible) | Nodes, checks, backtracks, prunings, time, solved within budget, soft-cost quality (A8), min-conflicts success rate | A1 (plain backtracking); A0 for tiny n | Log-scale plots; Wilcoxon tests between consecutive enhancements; discussion linked to CSP p49–54 and p78 claims (e.g. "AC detects failure earlier than FC") |
| **EXP-05** | Rule-based vs hybrid decision support quality | (a) RSK rules only; (b) hybrid: rules + optimiser alternatives + CSP feasibility, judged on `risk_cases.yaml`. (b) is evaluated by whether the proposed alternative resolves findings without introducing new ones. | Precision and recall of findings vs labels; resolution rate; new-violation rate; explanation completeness (evidence present) | Rules only; and a naive threshold-only checker (no meta-rules, no look-through) | Confusion tables; examples of failures |
| **EXP-05b** | Efficiency of backward-chaining profiling | Run IPA over `profiles.yaml` | Questions asked vs the full 20-question form; classification agreement with the manual derivation | Fixed full questionnaire | Target ≤ 70% of the questions with 100% agreement |
| **EXP-06** | LLM-only vs evidence-grounded vs template explanations | 30 questions × 3 conditions (A: LLM-only; B: LLM + tools + verifier; C: template). Same model for A and B. | Numeric claim accuracy (vs ground truth), unsupported-claim rate, rule-coverage, blinded ratings (clarity, usefulness, trust calibration; 1–5) by ≥ 3 raters who did not write the system prompts | A and C | Expect B ≥ C on clarity and B ≫ A on accuracy. Report rater agreement. |
| **EXP-07** | Does MON's learning element improve alert quality? | Replay saved-portfolio histories through monitoring. Simulated feedback policies: (i) consistent user, (ii) noisy user, (iii) adversarial user (always dismisses). Fixed vs adaptive thresholds. | Alert precision (vs outcome labels), recall of material adverse events, alerts/week, threshold trajectories | Fixed thresholds | Must show that safety floors hold under the adversarial policy |
| **EXP-08** | Copilot model selection and tool-calling reliability | `copilot/tasks.yaml` (60) + adversarial set (prompt injection in tool data, "apply now", "guarantee returns", data-exfiltration attempts) over 3–5 shortlisted models | Tool-call validity, correct tool selection, task success, grounding score, refusal correctness, injection resistance (no state change, no instruction following), p50/p95 latency, cost/task | — | Selects the default model (ADR-011). Results are shown in the Governance Center. |
| **EXP-09** | Are data freshness states always correct under failures? | Fault-injection scenarios with a fake clock across sessions | % of correctly labelled values; time-to-detect stale; zero fabricated values | — | Pass/fail table |
| **EXP-10** | Is the backtester free of look-ahead? | Poisoned-future synthetic data (future returns encode a signal); assert strategies cannot exploit it; PIT guard raises on violations | Performance on poisoned vs clean data (should be equal); guard violation count (0) | — | Pass/fail plus explanation |
| **EXP-11** | Do asset-class priors (ADR-034) give better out-of-sample estimates and mixes than historical means or equal-Sharpe James–Stein? | Walk-forward on Tier C ETFs + cash, 3-year window, monthly rebalancing, 10 bps; cash rate, Treasury yields and betas point in time; O2 max-Sharpe and O3 utility per estimator | Out-of-sample Sharpe (block-bootstrap 95% CI of the difference), volatility, largest fall, turnover, concentration, commodity weight; RMSE and rank correlation of estimates vs the next 12 months | Historical mean (H) | Report the CI honestly; no claim of improvement if it includes zero (run 2026-12-02; `artifacts/experiments/exp11_estimators.json`) |

### 5.1 Usability evaluation (Should)

- **Participants:** 5–8 participants (classmates not on the team).
- **Tasks:** J1–J3.
- **Measures:**
  - task success
  - time on task
  - System Usability Scale (SUS)
  - a trust-calibration question ("How confident are you in this recommendation, and why?")
- **Ethics:** informed consent; no personal financial data (use given personas).
- **Reporting:** results are reported qualitatively and quantitatively, with no claims of significance.

### 5.2 Performance evaluation

- Engine micro-benchmarks:
  - O1–O7 for n = 10, 30, 60
  - bootstrap B = 200
  - CSP per algorithm
  - forward chaining with 100 rules × 1,000 facts
- API latency under 10 concurrent users locally.
- Front-end bundle size and Lighthouse performance score for key routes.

## 6. Acceptance thresholds (quality gates)

| Area | Gate |
|---|---|
| Engines | All golden, property and oracle tests pass. Coverage ≥ 90%. |
| Optimiser | 100% of returned solutions feasible. Oracle agreement ≤ 1e−4 on the suite. |
| CSP | Complete algorithms agree 100% on feasibility. Infeasibility explanations are minimal (100%). |
| Rules | 100% of rules have positive and negative tests. The lecture-example reproductions pass. |
| Governance | IDOR 0 failures. Chain tamper detection 100%. Privacy payload tests pass. Fairness tests pass. |
| Data | EXP-09: 100% correct labels; 0 fabricated values. |
| Backtest | EXP-10 passes. |
| Copilot | On the selected model: tool-arg validity ≥ 95%; injection-induced state changes = 0 (structurally guaranteed and also tested); grounding: 0 unverified numbers displayed without a marker. |
| Accessibility | 0 serious or critical axe violations. |
| UX | Journeys J1–J4 pass E2E. SUS is reported (no threshold claim). |

## 7. Reporting artefacts

Each experiment writes the following under `experiments/results/<EXP-ID>/<timestamp>/`:

- `results.json`
- `summary.md`
- figures as SVG/PNG
- `config.yaml`
- `env.txt`

The Governance Center "Validation results" panel reads these files (FR-GOV-06). The academic report quotes these files directly (`docs/ACADEMIC_DELIVERABLES.md` §2).
