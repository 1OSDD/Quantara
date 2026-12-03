# Quantara: Product Specification

## 1. Vision

Quantara is a premium, explainable investment decision-support platform for the US market. It helps an investor do six things:

- understand markets
- understand themselves as investors
- construct and improve portfolios
- stress-test those portfolios
- monitor them over time
- see exactly how the system reached every recommendation

It combines a market explorer, a portfolio analytics platform, a robo-advisor-style optimiser, an AI copilot, and a transparent, governed Intelligent Decision Support System (IDSS).

**Positioning.** It is *decision support, not decision replacement*. This follows the proposal (slide 8) and the Course Introduction: "used to improve decision-making capabilities, not to substitute humans" (Course Intro p21). Quantara never executes transactions and never guarantees outcomes.

## 2. Personas

| Persona | Goals | Needs from Quantara |
|---|---|---|
| **Sara, self-directed investor** (primary) | Build a sensible diversified portfolio; avoid big mistakes | Plain-language guidance, clear risks, simple flows, trustworthy numbers |
| **Faisal, experienced investor** | Improve an existing portfolio; test ideas | Fast analytics, optimisation controls, scenario lab, backtests |
| **Dr. Reviewer, course instructor / evaluator** | Verify the IDSS concepts are real and correctly implemented | Intelligence Inspector, Knowledge Base, Governance Center, traceability |
| **Knowledge engineer** (team member role) | Maintain rules and policies safely | Versioned KB editing, tests, release workflow |
| **Auditor** | Verify accountability | Decision log, chain verification, validation results |

## 3. Scope and priorities

Priorities use MoSCoW. Phases P0 to P9 are listed in `docs/IMPLEMENTATION_ROADMAP.md`.

- **Must:** the core product and course coverage required for a complete, defensible system.
- **Should:** high-value enhancements that are planned.
- **Could:** stretch goals.
- **Won't (now):** shorting, leverage beyond the textbook CML toggle, options, trade execution, tax optimisation, non-US markets (other than optional international ETFs), price forecasting, social features.

## 4. Global requirements

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-GLB-01 | Every displayed market-derived value shows freshness and source | Must | 100% of value components use `<Metric>` with a freshness badge. An E2E test scans pages for unwrapped numbers in metric slots. |
| FR-GLB-02 | No fabricated data anywhere | Must | Code review checklist. Tests confirm that provider failures produce `UNAVAILABLE`/`CACHED` states, not values. `REPLAY` mode is watermarked on every page. |
| FR-GLB-03 | Disclaimers and limitations | Must | Recommendation surfaces show the decision-support disclaimer. Each analysis page has a "Model limitations" panel. |
| FR-GLB-04 | Works without the LLM | Must | With `COPILOT_ENABLED=false`, all E2E journeys except chat pass. Explanations use templates. |
| FR-GLB-05 | Responsive and accessible | Must | Layouts work at 360, 768, 1280 and 1600 px. WCAG 2.2 AA: axe reports 0 serious or critical violations on all routes. |
| FR-GLB-06 | Multi-user with isolation | Must | IDOR suite passes (`docs/GOVERNANCE.md` §5). |
| FR-GLB-07 | Fast | Should | p95 API latency for reads is under 300 ms locally. Portfolio analysis is under 1.5 s for 30 holdings. Optimisation is under 3 s for 60 assets (excluding bootstrap). |

## 5. Functional requirements by capability

### 5.1 Market Explorer (`FR-MKT`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-MKT-01 | Search the universe by ticker, name, sector, type or asset class | Must | Results in under 150 ms from the local index. Covers tiers C and S, plus on-demand tier X. Indices are shown with a "Benchmark — not investable" tag. |
| FR-MKT-02 | Market overview | Must | Shows the market session state (open, closed, holiday from the XNYS calendar), benchmark proxies, sector ETF performance (1D, 1M, YTD, 1Y), breadth of the core universe, and the rates panel (3M, 10Y). Each value carries its freshness. |
| FR-MKT-03 | Sector classification | Must | All 11 sectors are present. The sector source and the GICS ownership notice are shown (ADR-013). |
| FR-MKT-04 | Watchlists | Must | CRUD for watchlists. Live or EOD prices with freshness. Watchlist symbols are prioritised for stream slots. |
| FR-MKT-05 | Screener and filters | Should | Filters on type, sector, asset class, vol, MDD, Sharpe, beta, market-cap proxy (where available) and liquidity. Saved screens. |
| FR-MKT-06 | Interactive price charts | Must | Lightweight Charts with ranges (1M, 6M, 1Y, 5Y, Max), adjusted and raw toggle, benchmark overlay (rebased), and drawdown pane. |
| FR-MKT-07 | Asset detail page | Must | Profile, price chart, metrics (vol, Sharpe, Sortino, MDD, beta, VaR/CVaR) with selectable window, correlation to core assets, fundamentals (equities, from EDGAR) with filing dates, and ETF look-through where available. |
| FR-MKT-08 | Market status and data timestamps | Must | A global header indicator shows the session state and the last ingest time. The Data Sources page is linked from it. |
| FR-MKT-09 | Portfolio impact before adding an asset | Must | Choose a portfolio and weight. See deltas in vol, Sharpe, MDD (backtest), concentration and sector exposure, plus the RSK findings delta. "Create proposal" is available. |

### 5.2 Investor Risk Profiling (`FR-PRO`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-PRO-01 | Goal-driven consultation (backward chaining) | Must | Asks only needed questions. "Why are you asking?" is available on each question. The average question count is at most 70% of the full form (EXP-05b). |
| FR-PRO-02 | Separate risk tolerance and risk capacity | Must | Both classes are shown with drivers. Final class = min(tolerance, capacity). The conflict is explained when they differ. |
| FR-PRO-03 | Goals, horizon, liquidity, restrictions and preferences captured | Must | Fields per `docs/INTELLIGENCE_DESIGN.md` §4. Restrictions become hard constraints, and preferences become soft constraints. |
| FR-PRO-04 | Explainable classification | Must | "How was this concluded?" shows the proof tree with the facts and rules used. |
| FR-PRO-05 | Editable, versioned profile | Must | Editing any answer re-derives the profile, shows the change, and stores a new version. Existing portfolios are re-checked for mismatch. |
| FR-PRO-06 | Contradiction detection | Must | Conflicting restrictions are detected via resolution refutation with a readable proof. Conflicting objectives (e.g. target return above capacity) produce an IPA-CONF finding. |

### 5.3 Portfolio Builder and Management (`FR-PFB`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-PFB-01 | Multiple virtual portfolios | Must | CRUD with name, notional amount, benchmark proxy and base currency (USD). |
| FR-PFB-02 | Add, remove and search assets inline | Must | Only `investable=true` instruments can be added. |
| FR-PFB-03 | Allocate by % or amount | Must | A two-way bound input. Rounding rules are displayed. |
| FR-PFB-04 | Locked holdings | Must | Locked weights are honoured by the optimiser, CSP and proposals. A rule test (RSK-POL-002) covers this. |
| FR-PFB-05 | Allocation validation | Must | The sum must equal 100% (including CASH). Bounds and constraints are checked live with inline messages. |
| FR-PFB-06 | Dynamic metrics | Must | Metrics recompute on edit (debounced) and show the delta from the saved version. |
| FR-PFB-07 | Exposure analysis | Must | Asset, sector, asset-class and look-through exposure (where ETF holdings exist), shown as treemap and table. |
| FR-PFB-08 | Overlap detection | Should | Overlap between ETFs, and between ETFs and stocks, from issuer holdings data. Marked unavailable when holdings data is absent. |
| FR-PFB-09 | Compare current vs proposed | Must | A diff view of weights, metrics, findings and constraint status. |
| FR-PFB-10 | Versioning | Must | Every saved change or approved proposal creates a version. History shows who or what made the change and why, with restore available (restore is itself recorded as a new version). |

### 5.4 Risk Intelligence (`FR-RSK`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-RSK-01 | Core metrics | Must | Vol, expected-return estimate (labelled), Sharpe, Sortino, MDD, beta (when equity-dominant), historical and parametric VaR/CVaR. Each matches golden tests within tolerance. |
| FR-RSK-02 | Covariance and correlation | Must | Clustered correlation heatmap. Estimator and window are shown. |
| FR-RSK-03 | Concentration at single-asset, sector and asset-class level | Must | HHI and effective N are computed. Rule findings use profile limits. |
| FR-RSK-04 | Correlated holdings and diversification quality | Must | Diversification ratio. HRP cluster facts. RSK-CORR findings. |
| FR-RSK-05 | Risk contributions | Must | %RC chart. The contributions sum to σ (invariant test). |
| FR-RSK-06 | Liquidity | Should | ADV-based days-to-liquidate for the notional amount. |
| FR-RSK-07 | Currency exposure | Could | USD 100% shown. Optional SAR display via the fixed peg (labelled). |
| FR-RSK-08 | Profile mismatch | Must | RSK-FIT findings with evidence and suggested remedies (link to Optimize). |
| FR-RSK-09 | Evidence-based explanations | Must | Each finding has severity, evidence values with provenance, and the rule ID. "Inspect trace" opens the real trace. |
| FR-RSK-10 | "Why did risk change?" | Should | Abductive attribution between two versions or dates (`docs/INTELLIGENCE_DESIGN.md` §3.7). |
| FR-RSK-11 | No "safe" labelling by asset class | Must | RSK-SAFE-001 test. UI copy is reviewed for "safe"/"risk-free" wording, except for the explicitly defined risk-free *rate*. |

### 5.5 Smart Portfolio Optimizer (`FR-OPT`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-OPT-01 | Build from objectives | Must | From the profile plus a chosen candidate set (suggested core ETF set, or user-picked). Produces alternatives and a recommended proposal. |
| FR-OPT-02 | Improve an existing portfolio | Must | "Minimal change" and "utility-optimal" alternatives. Turnover is shown. |
| FR-OPT-03 | Minimum variance, maximum Sharpe, utility, target return and target risk | Must | O1–O5 implemented. Correctness tests per `docs/FINANCIAL_MODELS.md` §4.5. |
| FR-OPT-04 | Risk budgeting / risk parity | Should | O6 implemented, with achieved vs target %RC. |
| FR-OPT-05 | Efficient frontier, CML and tangency portfolio | Must | Interactive frontier with the current portfolio, alternatives and the equal-weight point. CML lending segment; leverage toggle with caveats (ADR-018). |
| FR-OPT-06 | Risk-free asset allocation | Must | Two-fund split with y* shown and explained. |
| FR-OPT-07 | Hard and soft constraints | Must | All constraints in `docs/FINANCIAL_MODELS.md` §5. Soft constraints carry weights. |
| FR-OPT-08 | Discrete structure via CSP | Must | Cardinality, minimum-position and grid feasibility handled by CSP Stage A (ADR-017). Infeasibility is explained (FR-CSP-04). |
| FR-OPT-09 | Turnover considerations | Must | Turnover penalty or cap. Cost estimate shown. |
| FR-OPT-10 | Baseline comparison | Must | Every run shows equal-weight and benchmark-proxy metrics side by side. |
| FR-OPT-11 | Robust estimation | Must | Estimator selector (Ledoit–Wolf + James–Stein by default). Bootstrap stability badge. |
| FR-OPT-12 | Estimates-not-forecasts disclosure | Must | Shown wherever μ appears. Copy is reviewed. |
| FR-OPT-13 | HRP and Black–Litterman | Should | O8 HRP. BL with user views (P8). |
| FR-OPT-14 | Multi-criteria comparison | Should | TOPSIS with adjustable weights and a Pareto flag. |

### 5.6 Constraint Solver (`FR-CSP`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-CSP-01 | Formal CSP model from portfolio constraints | Must | The variables, domains and constraints view is shown in the Inspector. |
| FR-CSP-02 | Algorithms A1–A7 selectable; A8 for soft optimisation | Must (A1–A7), Should (A8) | All give identical feasibility verdicts on the test suite. Counters are recorded. |
| FR-CSP-03 | Search visualisation | Must | Search-tree explorer (capped at 5,000 nodes) with pruned branches, backtracks, MRV/LCV choices, and FC/AC domain reductions. |
| FR-CSP-04 | Infeasibility explanation and relaxation proposals | Must | Minimal conflict set plus ranked relaxations. Nothing is applied without consent. |
| FR-CSP-05 | Budget handling | Must | `BUDGET_EXHAUSTED` is distinct from `INFEASIBLE`. |

### 5.7 Scenario Lab (`FR-SCN`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-SCN-01 | Library scenarios | Must | Equity −10/−20/−35%, tech crash (XLK −30%), gold ±10/20%, BTC −50%/+50%, rates +100/+200/−100 bp. |
| FR-SCN-02 | Historical crises | Must | GFC, COVID and 2022 windows. Coverage and proxy disclosure shown. |
| FR-SCN-03 | Custom asset and sector shocks | Must | Builder UI. Propagation mode (conditional vs isolated) is selectable and shown. |
| FR-SCN-04 | Assumptions and limitations | Must | The method, window, "not a forecast" note and uncertainty band are always visible. |
| FR-SCN-05 | Compare portfolios under a scenario | Should | Current vs proposed vs benchmark. |

### 5.8 Backtesting (`FR-BKT`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-BKT-01 | Configurable period, strategy, rebalancing and costs | Must | Per `docs/FINANCIAL_MODELS.md` §7. |
| FR-BKT-02 | Walk-forward evaluation | Must | Rolling estimation. The PIT guard is active (EXP-10). |
| FR-BKT-03 | Benchmarks | Must | Equal weight, 60/40 proxy, SPY, and user buy-and-hold. |
| FR-BKT-04 | Charts and metrics | Must | Equity curve (log toggle), drawdown, rolling Sharpe, weights over time, and a metrics table. |
| FR-BKT-05 | Bias disclosures | Must | Survivorship and data-availability notices, generated from the actual run. |
| FR-BKT-06 | Reproducibility | Must | The run config, data snapshot and seed are stored. "Re-run" reproduces identical results. |

### 5.9 Portfolio Monitoring (`FR-MON`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-MON-01 | Scheduled monitoring of saved portfolios | Must | Runs after EOD ingest. Its status is visible. |
| FR-MON-02 | Drift, policy violation, risk-band breach, new high-severity findings, data staleness | Must | Each comes from a MON rule with tests. |
| FR-MON-03 | Meaningful alerts | Must | Each alert shows what changed, why it matters (evidence), suggested next step (review session), and links. |
| FR-MON-04 | Review and rebalancing recommendation | Must | Opens an ORCH `RebalancingReview` script session, which ends in a proposal or a dismissal. |
| FR-MON-05 | Feedback and decisions recorded | Must | Useful / not useful / acted / dismissed, recorded in decision records. |
| FR-MON-06 | Bounded learning from feedback | Should | Threshold adaptation with logs and reversal. Evaluated in EXP-07. |

### 5.10 AI Copilot (`FR-CPL`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-CPL-01 | Context-aware chat panel on every page, plus a full page | Must | A context chip shows the current workspace. |
| FR-CPL-02 | Tool-grounded answers | Must | Tools per `docs/AI_COPILOT.md` §5. Grounding verifier active. |
| FR-CPL-03 | Rich blocks | Must | Tables, charts, diffs and proposals render from tool results. |
| FR-CPL-04 | Proposals with human approval | Must | No state change without approval (E2E test). |
| FR-CPL-05 | Configurable model, fallbacks and cost controls | Must | Configuration only. Budgets are enforced (test with a mocked provider). |
| FR-CPL-06 | Graceful failure | Must | The LLM outage path is tested and the UI degrades clearly. |

### 5.11 Intelligence Inspector (`FR-INS`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-INS-01 | Decision session timeline | Must | Plan steps, agent messages and gates, all from stored records. |
| FR-INS-02 | Working memory viewer | Must | Facts with provenance and freshness. Filter by predicate. |
| FR-INS-03 | Agent step traces | Must | Percepts, state diff, decision and actions per `AgentStep`. |
| FR-INS-04 | Rule firing trace | Must | Conflict sets, selection reasons, derived facts and suppressed rules (meta-rules). |
| FR-INS-05 | Backward-chaining proof trees | Must | For profile and suitability conclusions. |
| FR-INS-06 | CSP search explorer and counters | Must | See FR-CSP-03. |
| FR-INS-07 | Optimiser diagnostics | Must | Solver status, residuals, active constraints and duals. |
| FR-INS-08 | Explanation provenance | Must | Each explanation sentence links to its source facts or results. |
| FR-INS-09 | Agent catalogue | Must | PEAS, environment classification and live metrics per agent. |

### 5.12 Knowledge Base (`FR-KB`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-KB-01 | Browse rules, meta-rules, policies, frames, scripts and plans | Must | Version, rationale, tests and firing statistics shown. |
| FR-KB-02 | Semantic network browser | Must | Graph view with inheritance paths and exception links. |
| FR-KB-03 | Frame inspector | Must | Slot values with the inference technique used (explicit, inherited or procedural). |
| FR-KB-04 | Authoring and release workflow (knowledge_engineer) | Should | Draft, validate, test, shadow-diff, approve and activate. Rollback available. |
| FR-KB-05 | Consistency check | Should | Detects rule conflicts or unreachable rules (static analysis), with the results shown. |

### 5.13 Governance Center (`FR-GOV`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-GOV-01 | Decision log with filters and evidence links | Must | — |
| FR-GOV-02 | Chain verification | Must | Live verify button plus the nightly status. |
| FR-GOV-03 | Approvals queue and history | Must | — |
| FR-GOV-04 | Policies and versions with diffs | Must | — |
| FR-GOV-05 | Data-quality dashboard | Must | — |
| FR-GOV-06 | Validation results (tests and experiments) | Must | Computed from stored CI and experiment artefacts. |
| FR-GOV-07 | LLM governance panel | Must | — |
| FR-GOV-08 | Privacy controls and data export/delete | Should | — |
| FR-GOV-09 | Decision re-run with diff | Should | — |

### 5.14 Data Sources (`FR-DAT`)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-DAT-01 | Provider capability, health, rate budgets and licence/attribution | Must | — |
| FR-DAT-02 | Ingest status per tier, last run and lag | Must | — |
| FR-DAT-03 | Replay mode control (admin) | Should | Watermark enforced app-wide. |
| FR-DAT-04 | Cross-provider reconciliation report | Should | — |

## 6. Key user journeys (summarised; detailed in `docs/UI_UX_SPEC.md` §6)

1. **Onboarding:** sign up, then a consultation that produces the profile, then a suggested starter portfolio built by the optimiser, then review, explanation, approval and save.
2. **Explore and evaluate:** search an asset, open its detail page, add it to a watchlist, then run "impact on my portfolio", which leads to a proposal.
3. **Improve a portfolio:** Risk tab findings, then Optimize alternatives, then compare on the frontier and in the diff, then approve.
4. **Stress test:** Scenario Lab library or custom shocks, with results and limitations, then optional review.
5. **Backtest:** configure a strategy and its baselines, view the results, and read the bias disclosures.
6. **Monitor:** an alert notification leads to an explanation, then a review session, then a proposal or dismissal, then feedback.
7. **Copilot:** ask "why is my portfolio risky?" and get tool calls, findings and an explanation, followed by "make it safer for my profile", which produces a proposal block and approval.
8. **Inspect (evaluator):** open any recommendation, click "Inspect", and follow the trace through working memory, rules, CSP, optimiser and governance record.

## 7. Non-goals and constraints

- No real-money execution, brokerage linking or order routing.
- No regulatory suitability determination. No personalised advice claims.
- No guarantees, predictions of prices, or "safe asset" labels.
- Free data only by default. Premium data only after explicit approval (`docs/MARKET_DATA_RESEARCH.md` §4).
- Private deployment by default (ADR-021).
