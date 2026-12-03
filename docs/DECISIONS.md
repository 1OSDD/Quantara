# Architectural Decision Records (ADR)

Each ADR records context, decision, alternatives, and consequences.

- **Status values:**
  - `Accepted`: settled.
  - `Provisional`: to be confirmed by a P0 spike or experiment.
  - `Superseded`: replaced by a later ADR.
- **Changing a decision:** write a new ADR and mark the old one `Superseded`. Do not edit the old one silently.

All decisions dated 2026-11-30 (Phase 01) unless noted.

---

## ADR-001: Modular monolith, not microservices
- **Status:** Accepted
- **Context:**
  - Team of 4 plus AI coding agents.
  - Local Windows demo first.
  - Strong need for end-to-end traceability (one decision touches data, rules, solver, and LLM).
- **Decision:** One FastAPI backend process hosts:
  - the API
  - agents
  - scheduler (APScheduler)
  - Server-Sent Events

  Modules are separated by package boundaries and typed interfaces (`docs/ARCHITECTURE.md` §4).
- **Alternatives rejected:**
  - Microservices: deployment, observability and transactional consistency cost far exceed any benefit at this scale.
  - Serverless functions: long-running solvers and WebSocket upstreams fit poorly.
- **Consequences:**
  - Simple deploy (one image plus Postgres) and in-process tracing.
  - Must enforce module boundaries with import-linter rules (P0).
  - Heavy computations run in a bounded worker pool (`concurrent.futures`) to keep the event loop responsive.

## ADR-002: Python for all analytical and reasoning engines
- **Status:** Accepted
- **Context:** The required libraries exist only or best in Python:
  - numerical: NumPy, SciPy, CVXPY, scikit-learn
  - market calendars
  - course tooling (Course Intro p34–35 lists Python, Pandas, NumPy, scikit-learn)
- **Decision:** All engines are written in Python 3.12: analytics, optimization, CSP, rules, agents, scenarios, backtests, CBR.
- **Alternatives rejected:** TypeScript engines (weak numerical ecosystem); Rust/Julia (team familiarity, integration cost).
- **Consequences:** The frontend never computes financial metrics. It only formats values.

## ADR-003: Vite + React + TypeScript SPA (not Next.js, not Streamlit)
- **Status:** Accepted
- **Context:**
  - Highly interactive, authenticated application; SEO is irrelevant.
  - Premium UI is a primary objective.
  - The original proposal (slide 11) used Streamlit.
- **Decision:** Vite + React + TypeScript, using:
  - TanStack Router and TanStack Query
  - Tailwind CSS with shadcn/ui (Radix primitives)
  - A static build, served by FastAPI in production

  Type safety comes from an OpenAPI-generated client (`openapi-typescript` + `openapi-fetch`).
- **Alternatives rejected:**
  - Streamlit: its UI ceiling is too low, and fine-grained interaction (search-tree explorer, approval flows) is hard.
  - Next.js: SSR/RSC adds a second server runtime and complexity with no benefit behind auth.
  - Plain Python templating: weak interactivity.
- **Consequences:** Two toolchains (uv, pnpm). Deployment stays a single container.

## ADR-004: PostgreSQL as the only datastore
- **Status:** Accepted
- **Context:**
  - About 600 instruments × about 2,500–7,500 daily bars is at most a few million rows.
  - Needs relational integrity: portfolios, versions, decisions, audit.
  - Course Intro p34 lists PostgreSQL.
- **Decision:** PostgreSQL 16 for everything:
  - prices
  - metadata
  - knowledge versions
  - decisions
  - audit
  - cases
  - cache tables (with TTL columns)
- **Alternatives rejected:**
  - Redis: in-process LRU plus Postgres cache tables suffice; no cross-process cache need.
  - TimescaleDB: not needed at this volume.
  - SQLite: weak concurrency for scheduler plus API, and diverges from cloud deploy.
  - DuckDB/Parquet: could accelerate experiments later; revisit with an ADR if profiling shows need.
- **Consequences:** Docker Desktop is required on Windows for local Postgres. A docs fallback for native Postgres install is provided in P0.

## ADR-005: CVXPY with the Clarabel solver for continuous optimization
- **Status:** Accepted (solver availability on Windows verified in P0)
- **Context:**
  - Needs min-variance, max-Sharpe (via convex reformulation), utility, target return/risk, risk budgeting, turnover penalties, and linear constraints.
  - Must be correct and inspectable.
- **Decision:**
  - CVXPY models written explicitly in `optimization/`.
  - Default solver is Clarabel (open-source interior point); OSQP/SCS are fallbacks.
  - PyPortfolioOpt is a test-only oracle for cross-validation.
- **Alternatives rejected:**
  - `scipy.optimize.minimize` (SLSQP): weaker guarantees and diagnostics for constrained QPs.
  - PyPortfolioOpt as the engine: less control over constraints and traces, and an opaque dependency for academic inspection.
  - Gurobi: licence cost.
- **Consequences:**
  - Every solve records solver status, iterations, primal/dual residuals and constraint activity, exposed in the Inspector.

## ADR-006: Custom Python rule engine (not Prolog, experta, or CLIPS)
- **Status:** Accepted
- **Context:**
  - Course content taught (KR deck):
    - production systems (p19–21)
    - forward and backward chaining with traces (p93–104)
    - meta-rules and conflict resolution (p84–85, 89)
    - explanation facility (p21)
  - Prolog is listed on the agenda, but no Prolog syntax is taught (KR p2, p150–167 contain VisiRule only).
- **Decision:** A purpose-built engine (about 1–2k LOC) in `knowledge/engine` with:
  - a YAML rule DSL with variables (first-order pattern matching)
  - a working memory with provenance
  - forward chaining and backward chaining
  - pluggable conflict-resolution strategies
  - meta-rules
  - a complete structured trace
- **Alternatives rejected:**
  - SWI-Prolog via pyswip: Windows integration friction, harder trace capture for UI, and team unfamiliarity.
  - experta: unmaintained.
  - clipspy: C dependency; traces are less accessible.
  - Drools: JVM.
- **Consequences:**
  - The engine itself needs rigorous tests (`docs/EVALUATION_PLAN.md` §4.4).
  - An optional read-only export of the rule base to Prolog-style clauses may be added for the report (Could).

## ADR-007: Custom CSP solver for discrete allocation
- **Status:** Accepted
- **Context:**
  - The course teaches these algorithms (CSP deck):
    - backtracking (p48)
    - MRV, degree, LCV (p50–52)
    - forward checking (p53–57)
    - arc consistency (p78–84)
    - local search (p85–87)
  - Comparative experiments need instrumented algorithms.
- **Decision:**
  - Implement these algorithms in `csp/` with counters (nodes, checks, backtracks, prunings) and an optional search-tree trace.
  - Generalised arc consistency and bounds propagation for n-ary sum/cap constraints are labelled extensions (External: Russell & Norvig ch. 6).
- **Alternatives rejected:**
  - OR-Tools CP-SAT as the primary solver: the algorithms are hidden, which defeats the academic purpose. CP-SAT may be used as an optional correctness/performance reference in experiments (Could).
  - python-constraint: limited instrumentation.
- **Consequences:**
  - Problem sizes must be bounded (≤ about 25 variables, grid ≥ 2.5%).
  - Documented in `docs/INTELLIGENCE_DESIGN.md` §5.

## ADR-008: Six agents plus Copilot; Scenario, Backtest and Explanation are services
- **Status:** Accepted
- **Context:**
  - The brief proposed 8 agents.
  - The brief also requires that every agent have a goal, percepts, state, a policy, actions, and measurable behaviour.
  - Agents deck p11: "Agent = goal-directed control loop around models and tools".
- **Decision:**
  - Agents: `ORCH` (BDI), `MDA` (model-based reflex), `IPA` (goal-based, backward chaining), `RSK` (knowledge-based/abductive), `OPT` (utility-based), `MON` (learning), `CPL` (LLM tool-loop).
  - Scenario, Backtest and Explanation are stateless services invoked as tools.
- **Alternatives rejected:**
  - 8 agents: would rename functions as agents, which the brief forbids.
  - Single monolithic agent: loses role separation and the Agents deck p9 multi-agent learning objective.
- **Consequences:** `docs/INTELLIGENCE_DESIGN.md` §2 defines PEAS, environment, state, policy and metrics for each agent.

## ADR-009: No agent orchestration framework
- **Status:** Accepted
- **Decision:**
  - Agents coordinate through a custom **blackboard** (shared working memory, persisted per decision session).
  - They exchange typed messages (`inform`, `request`, `propose`, `refuse`, `failure`), all logged to the decision trace.
- **Alternatives rejected:**
  - LangGraph, CrewAI, AutoGen: opaque control flow and LLM-centric assumptions, harder to prove that symbolic components decide. Dependency churn.
- **Consequences:** About 500 LOC of coordination code that we own and test.

## ADR-010: Copilot is a single LLM agent with tools
- **Status:** Accepted
- **Context:** Agents deck p9 lists multi-agent challenges: coordination overhead, inconsistent assumptions, communication errors. Multiple LLM agents multiply cost and hallucination surfaces.
- **Decision:**
  - One LLM tool-calling loop.
  - Specialised reasoning is delegated to deterministic agents and services through tools.
- **Consequences:** Simple cost control and evaluation. Multi-agent behaviour lives in the deterministic layer, where it can be verified.

## ADR-011: OpenRouter with configurable models selected by an evaluation harness
- **Status:** Accepted (model choice Provisional until P6)
- **Context:**
  - OpenRouter offers an OpenAI-compatible API with tools, structured outputs (support varies per endpoint), `models` fallbacks, `provider.require_parameters`, and `data_collection: "deny"`/`zdr` (verified 2026-11-30; see `docs/AI_COPILOT.md` §2).
  - The model landscape changes quickly.
- **Decision:**
  - The model ID is configuration (`COPILOT_MODEL`, `COPILOT_FALLBACK_MODELS`).
  - Default chosen in P6 by EXP-08 (tool-call validity, schema adherence, grounding, latency, cost) over a shortlist from the live `/api/v1/models` endpoint.
  - Requests require `require_parameters: true` and `data_collection: "deny"`.
- **Consequences:** No model IDs are hard-coded in docs or code.

## ADR-012: Free data stack: Alpaca (primary), Tiingo (long history), FRED, SEC EDGAR
- **Status:** Accepted (several capabilities Provisional pending P0 spikes)
- **Context:** User requires free providers maximised, with an upgrade path. Findings are in `docs/MARKET_DATA_RESEARCH.md`.
- **Decision:**

  | Provider | Role |
  |---|---|
  | Alpaca free | US stock and ETF daily bars since 2016, IEX real-time stream (30 symbols), asset list, crypto |
  | Tiingo free | 30+ years adjusted EOD for the core ETF universe (≤ 500 symbols/month), cross-provider reconciliation |
  | FRED | Risk-free rate and yields |
  | SEC EDGAR | Fundamentals and CIK/SIC |
  | CoinGecko | Crypto fallback (Provisional) |

  The provider-agnostic `MarketDataProvider` interface allows premium providers to drop in.
- **Alternatives rejected:**
  - Alpha Vantage: 25 requests/day; adjusted daily data is premium.
  - Twelve Data: 800 requests/day; no splits or dividends on free.
  - Finnhub: free candles not available (unverified).
  - Massive: free tier too limited (unverified).
  - yfinance: unofficial; ToS risk.
- **Consequences:**
  - No consolidated real-time quotes; IEX live data is labelled as such.
  - Free licences are "internal/personal use", so private deployment only (ADR-021).

## ADR-013: Sector classification source
- **Status:** Provisional (licensing stance to be confirmed by the team)
- **Context:** GICS is the joint property of MSCI and S&P DJI; redistribution requires written permission (MSCI/S&P notices, see `docs/REFERENCES.md`). The brief requires "all 11 GICS sectors".
- **Decision:**
  - Store the sector label per equity from the iShares IVV holdings file (publicly downloadable).
  - Record provenance (source URL, download date).
  - Disclose GICS ownership in the UI and docs; use for non-commercial academic purposes only.
  - SEC EDGAR SIC code is a public-domain fallback with a documented SIC-to-sector mapping labelled "Quantara approximation".
  - Sector ETFs (XLK, XLF, and so on) represent sectors as investable instruments.
- **Alternatives considered:**
  - Licensing GICS Direct: cost.
  - SIC only: loses the familiar 11-sector view.
- **Consequences:** Must not be redistributed publicly. Revisit if public deployment is ever considered.

## ADR-014: Indices are non-investable; ETFs are tracking proxies
- **Status:** Accepted
- **Decision:**
  - Instrument types are `INDEX` (SPX, NDX, DJI; `investable=false`) and `ETF` with `tracks=<index>`.
  - Benchmarks for analytics use total-return ETF proxies (SPY, QQQ, DIA), labelled "tracking proxy, includes fees and tracking error".
  - Index levels are displayed only if a licence-compatible source is verified (FRED series, P0 spike).
- **Consequences:** The Portfolio Builder rejects `investable=false` instruments.

## ADR-015: Analytics on daily adjusted bars; live quotes are display-only
- **Status:** Accepted; amended by ADR-030 (price basis policy when total-return data is unavailable)
- **Decision:**
  - All risk, optimization, scenario and backtest computations use daily total-return-adjusted closes.
  - Intraday or live quotes update displayed prices and marked-to-market values only, with freshness labels.
- **Rationale:** Free intraday data is single-venue (IEX). Daily data is consistent across providers and sufficient for allocation decisions.

## ADR-016: Robust estimation defaults
- **Status:** Provisional (validated by EXP-03)
- **Decision:**
  - Covariance: Ledoit–Wolf shrinkage.
  - Expected returns: James–Stein shrinkage toward the cross-sectional mean (default); naive historical mean is available but labelled "high estimation error".
  - Black–Litterman is optional (Should, P8).
  - Weight caps act as regularisation.
- **Rationale:** Mean-variance is highly sensitive to mean estimates (see `docs/FINANCIAL_MODELS.md` §4).
- **Consequences:** EXP-03 compares estimators out-of-sample. If shrinkage does not help, this ADR is revised.

## ADR-017: CSP–optimizer decomposition
- **Status:** Accepted
- **Decision:**
  - **Stage A (CSP):** decides discrete structure: which assets are held, cardinality, minimum-position semantics, and grid-feasible allocations satisfying all hard constraints. It also scores soft constraints.
  - **Stage B (CVXPY):** optimises continuous weights restricted to Stage A's support set under the same hard constraints.
  - Claims are limited to stage-wise feasibility and Stage-B optimality given the support. No global MIQP optimality is claimed.
- **Alternatives:** Mixed-integer QP via a MIP solver: requires a commercial or less-inspectable solver, and the CSP algorithms would not be exercised.

## ADR-018: Capital Market Line shown as lending segment by default
- **Status:** Accepted
- **Decision:**
  - Tangency portfolio is computed under user constraints (long-only, caps).
  - The CML is drawn from rf to tangency (lending).
  - Borrowing (leverage) is an off-by-default toggle with explicit assumptions.
  - The UI states deviations from textbook CML assumptions.

## ADR-019: Append-only, hash-chained decision records
- **Status:** Accepted
- **Decision:**
  - Every recommendation, proposal, approval or rejection, alert and copilot tool action writes a `decision_record`.
  - Each record contains `prev_hash` and `hash = SHA-256(canonical_json(record) || prev_hash)`.
  - A verifier endpoint recomputes the chain.
- **Rationale:** Tamper evidence (not tamper-proofing), reproducibility, and accountability (`docs/GOVERNANCE.md` §4).

## ADR-020: Server-Sent Events to the browser
- **Status:** Accepted
- **Decision:**
  - The backend holds the single upstream WebSocket to Alpaca and fans out quotes and events to browsers via SSE.
  - Copilot token streaming also uses SSE.
- **Alternatives:** Browser WebSockets: bidirectional channels are not needed; SSE is simpler to proxy and reconnect.

## ADR-021: Local-first deployment, cloud-ready
- **Status:** Accepted; amended by ADR-029 ("cloud-ready" means a single-instance deployment; the process is not stateless)
- **Decision:**
  - `docker compose up` runs Postgres and the app on Windows (Docker Desktop).
  - The app is 12-factor: config via environment variables, stateless process, health checks.
  - A private cloud host (single VM or PaaS) is possible without code changes.
  - Public deployment is gated by data licensing review (ADR-012, ADR-013).

## ADR-022: Diagrams as Mermaid in Markdown
- **Status:** Accepted
- **Rationale:** The report requires original, editable figures (Project Instructions p4). Mermaid is editable text, versioned, and can be exported to SVG or draw.io.

## ADR-023: Python 3.12 pinned via uv
- **Status:** Provisional (P0 verifies wheels for CVXPY, Clarabel, scikit-learn on Windows)
- **Context:** The local machine has Python 3.14. Scientific wheels may lag new Python releases.
- **Decision:** `uv` manages an isolated 3.12 interpreter. Upgrading requires a green CI matrix.

## ADR-024: Charting libraries
- **Status:** Accepted
- **Decision:**
  - TradingView Lightweight Charts for price and performance time series (Apache-2.0; attribution notice required).
  - Apache ECharts for analytical charts: frontier scatter, CML, heatmaps, treemaps, the CSP search tree, sankey/graph for the semantic network.
  - One shared theme from design tokens.
- **Alternatives:**
  - Plotly: heavy bundle, generic look.
  - Recharts: limited for heatmap, graph and large scatter.
  - Raw D3/visx: highest control but highest cost; allowed for bespoke components (e.g. CSP tree) if ECharts proves limiting.

## ADR-025: Rule thresholds are versioned policy assumptions
- **Status:** Accepted
- **Decision:**
  - Every numeric threshold lives in `backend/knowledge/policies/*.yaml` with a `rationale` and a `source` (`policy_assumption`, `literature`, or `user_setting`).
  - The UI labels thresholds as "Quantara policy assumption" unless sourced otherwise.

## ADR-026: No price-prediction ML
- **Status:** Accepted
- **Decision:**
  - Quantara does not forecast prices.
  - "Predictive" analytics means estimates with uncertainty (covariance, scenario impacts, CBR analogues), explicitly labelled "estimate, not forecast".
  - ML is used for knowledge extraction: clustering for HRP and correlation clusters, kNN retrieval for CBR.

## ADR-027: Authentication and sessions
- **Status:** Accepted
- **Decision:**
  - Backend-managed accounts: argon2id password hashing, server-side sessions in Postgres, httpOnly SameSite=Lax cookies, CSRF token for mutating requests.
  - Roles: `investor`, `knowledge_engineer`, `auditor`, `admin`.
- **Alternatives:** External IdP/OAuth: unnecessary for local deployment, and can be added later behind the same session interface.

## ADR-028: Portfolio-centric information architecture
- **Status:** Accepted
- **Decision:**
  - Optimize, Risk, Scenarios, Backtest and History are tabs inside a Portfolio Workspace, not top-level silos.
  - Inspector, Knowledge Base, Governance Center and Data Sources form the "Intelligence" section.
- **Rationale:** Users reason about a portfolio. Lenses share context and reduce navigation (`docs/UI_UX_SPEC.md` §3).

## ADR-029: Single application instance; singleton duties behind replaceable interfaces
- **Status:** Accepted (risk R12, identified in `docs/PHASE_01_HANDOVER.md`)
- **Context:**
  - The single backend process runs four duties that must not be duplicated:
    - the APScheduler jobs
    - the one upstream Alpaca WebSocket
    - the in-process event bus that feeds SSE
    - the in-memory quote cache
  - Running two copies of the app would cause four problems:
    - Scheduled jobs would run twice: double ingestion, double alerts and duplicate decision records.
    - A second upstream stream would open. Alpaca's limit on concurrent connections for the free plan is [U].
    - Events would reach only the browsers connected to the instance that produced them.
    - The 30-symbol subscription set would split between the two instances.
  - ADR-021's "stateless process" and "without code changes" claims therefore hold only for a single instance.
- **Decision:**
  1. **Supported topology for v1:** exactly one app instance, locally and in private cloud. Compose and the deployment configuration set one replica.
  2. **Singleton guard.**
     - At startup the app takes a session-level Postgres advisory lock (`pg_try_advisory_lock`) on a dedicated connection.
     - If another instance holds the lock, the process exits with a non-zero code and a clear log message. It does not run in a degraded mode.
     - If the lock connection drops while running, the instance stops its singleton duties immediately and `/readyz` reports not ready.
  3. **Interfaces.** The singleton duties sit behind `Scheduler`, `QuoteStream`, `EventBus` and `JobRunner` interfaces. The v1 implementations are in-process. State that must survive a restart already lives in Postgres: sessions, jobs, rate budgets, proposals and decision records.
  4. **Process role.** Each process reads `QUANTARA_ROLE ∈ {all, api, worker}`. v1 implements and supports only `all`.
- **Scale-out path.** This is recorded here so that scaling out is extension work rather than a redesign. **It is not built.**
  - Run the `api` role as N replicas, which are stateless apart from a per-replica quote cache.
  - Run one `worker` replica. It holds the advisory lock and runs the scheduler, the upstream stream and the job runner.
  - Add an `EventBus` adapter on Postgres `LISTEN/NOTIFY`. Payloads are at most 8,000 bytes, so events carry IDs and small deltas only.
  - No Redis is introduced, which keeps ADR-001 and ADR-004.
  - Module boundaries and callers stay the same. The work is the adapter, the role switch and their tests.
- **Alternatives rejected:**
  - **Redis pub/sub:** extra infrastructure (ADR-004).
  - **A separate worker process from day one:** two processes to manage on Windows, with no current benefit.
  - **Several replicas relying on idempotency:** idempotency cannot prevent duplicate upstream streams or duplicate alerts.
- **Consequences:**
  - ADR-021 is amended.
  - There is no high availability: a restart causes a short outage. That is acceptable for a private academic deployment.
  - A P0 test checks that a second instance refuses to start.

## ADR-030: Price basis policy and total-return coverage
- **Status:** Accepted. Item 4 (mixing rules) is **superseded by ADR-031**. The data source choice stays Provisional until the keyed P0 Alpaca spike (risk R1); the credential-free findings of 2026-11-30 are in `docs/MARKET_DATA_RESEARCH.md` §10.1.
- **Context:**
  - ADR-015 requires total-return-adjusted closes.
  - Two facts are [U]: whether Alpaca's free daily bars include dividend adjustment, and whether its corporate-actions endpoint is available on the free plan.
  - Tiingo provides adjusted closes and `divCash` [V], but its free plan allows only 500 unique symbols per month [V].
    - The Tier C ETFs need about 40 of those every month.
    - That leaves about 460, which cannot also cover the roughly 503 Tier S symbols.
  - Price-return series understate the returns of dividend payers by roughly their dividend yield. Mixing bases silently would therefore bias μ, Sharpe ratios, optimisation and backtests.
- **Decision:**
  1. **Every daily series carries a basis** (`docs/FINANCIAL_MODELS.md` §1.1):
     - `split_dividend`: total return, adjusted by the provider
     - `reconstructed`: split-adjusted closes plus split-adjusted cash dividends
     - `split_only`: price return; no dividend data

     Raw unadjusted bars are never used for analytics.
  2. **Source order for each instrument:**
     1. Alpaca `split_dividend`, if the spike confirms it.
     2. Reconstruction from Alpaca dividends, if the free plan exposes them.
     3. Tiingo adjusted closes or `divCash`.
     4. `split_only`, labelled.
  3. **Tiingo quota allocation (Policy):**
     - The Tier C ETFs are always total return from Tiingo.
     - Up to 400 more symbols per month, keeping at least 40 in reserve, go to Tier S and X instruments that are **in use**.
     - "In use" means, in priority order: held in a portfolio, then in an active candidate set, then on a watchlist.
     - Everything else is `split_only` and labelled.
     - The allocator is part of `data` and records its decisions in `rate_budget`.
  4. **Mixing rules:**
     - *Risk-only measures* may combine `split_dividend` and `reconstructed` freely. These are volatility, correlation, VaR/CVaR, beta and risk contributions.
       - They may include `split_only` series with a warning.
       - The effect is small: one ex-date step of about the quarterly dividend.
     - *Mean-dependent outputs* need a total-return basis for every asset with non-zero weight. These are Sharpe, Sortino, CAGR, O2–O5, O7, backtests and experiments.
       - First the router tries to upgrade the series using the remaining quota.
       - If it cannot, the output is still computed, carries a `DATA_BASIS_PRICE_ONLY` warning naming the assets, and rule RSK-DQ-004 fires.
     - *Headline experiments* use Tier C only, which is always total return.
  5. **Reconciliation gate.** A source of reconstructed series is accepted only after it passes reconciliation against Tiingo adjusted closes on a Tier C sample (median absolute difference ≤ 0.1%; `docs/MARKET_DATA_RESEARCH.md` §7).
  6. **The basis is part of provenance.** It is recorded in:
     - `price_bar_daily.adj_basis`
     - the `source.basis` field of every wrapped metric
     - the basis coverage of each dataset snapshot
     - decision records
- **Alternatives rejected:**
  - **Assume Alpaca bars are total return:** unverified, so it would be a silent assumption.
  - **Price return everywhere:** biased toward non-payers, and contradicts ADR-015.
  - **Scraping dividend data:** terms-of-service risk.
- **Optional upgrade.** Tiingo Power ($30/month) removes the quota limit for Tier S. It requires the user's approval.
- **Consequences:**
  - ADR-015 is amended: total return is the target basis, and where it is unavailable the output is labelled rather than assumed.
  - Mean-dependent analytics for stocks outside the in-use set may be price return until they are upgraded.
  - The P0 spike result selects branch 1, 2 or 3 and is recorded in `docs/MARKET_DATA_RESEARCH.md` §10.

## ADR-031: Return-basis compatibility policy (refines ADR-030 item 4)
- **Status:** Accepted (P0). Implemented in `backend/src/quantara/core/basis.py` and covered by property tests in `backend/tests/test_basis_policy.py`.
- **Context:**
  - ADR-030 item 4 let mean-dependent outputs, including return-sensitive optimisation, run on a mix of total-return and price-return series with only a warning.
  - The architecture review found this unsafe. A mean-variance or max-Sharpe optimiser fed a mix systematically understates the expected return of dividend payers by roughly their yield, and so tilts away from them. That is a silent comparison of incompatible estimates. A warning does not remove the bias from the recommended weights.
- **Decision.** Every multi-asset computation declares an output kind, and `assess()` decides from the *participating* inputs (non-zero or unknown weight):

  | Output kind | Total return only | Price return only | Mixed |
  |---|---|---|---|
  | `RISK_ONLY` (vol, correlation, VaR/CVaR, beta, risk contributions, min-variance, risk parity, HRP) | Allowed | Allowed + `DATA_BASIS_PRICE_ONLY` warning | Allowed + warning |
  | `MEAN_DESCRIPTIVE` (Sharpe, Sortino, CAGR, realised performance) | Allowed | Allowed + warning; effective class reported | Allowed + warning; class `mixed` reported |
  | `RETURN_OPTIMIZATION` (O2–O5, O7, utility ranking and backtests of these) | Allowed | **Refused** unless the caller opts in; then labelled price return | **Always refused** (`DATA_BASIS_INCOMPATIBLE`) |
  | `HEADLINE_EXPERIMENT` (EXP-01..03 and any reported evaluation) | Allowed only if every series shares **one identical** total-return basis | Refused | Refused |

  - **Comparisons** (alternative vs alternative, portfolio vs benchmark) must share one non-mixed return class (`assert_comparable`); otherwise `DATA_BASIS_INCOMPATIBLE`.
  - **Remedies offered on refusal**, in order: upgrade the price-return assets to total return (ADR-030 routing and quota), exclude them, or switch to a risk-only objective.
  - `split_dividend` and `reconstructed` are both total return, but headline experiments do not mix them. This keeps the evaluation basis identical across compared strategies.
  - Price-return assets are always named in the warning (never just counted).
- **Alternatives rejected:**
  - **Warn and continue** (ADR-030 item 4): the bias survives into the weights.
  - **Impute dividends from a yield assumption:** fabricated data (CLAUDE.md rule 1).
  - **Refuse everything that is not total return:** it would block risk-only analysis, which price-return data supports well.
- **Consequences:**
  - The optimiser (P4) and the backtester (P7) call `assess(...).raise_if_refused()` before solving.
  - The UI offers the remedies in the refusal state.
  - Headline experiments run on Tier C with one provider basis, recorded in the experiment manifest.


## ADR-032: Alpaca total-return bars from 2021, chained daily updates (resolves the ADR-030 R1 branch)
- **Status:** Accepted (2026-12-01). Implemented in `backend/src/quantara/data/ingestion.py` (`_plan`, `chain_at_overlap`, `ALPACA_TR_HISTORY_START`) and `providers.py` (`AlpacaProvider.daily_bars(total_return=True)`). Tests: `tests/test_market_data.py::test_chain_at_overlap_preserves_every_provider_return` and `::test_alpaca_total_return_route_and_chained_update`.
- **Context:**
  - Investors saw "Stale" prices repeatedly. Investigation on 2026-12-01 found three causes:
    1. The scheduled ingestion job had never run; only CLI runs appear in `ingestion_run`.
    2. Tiingo is per-symbol at 45 requests/hour (our gate on a 50/hour plan), so a nightly run cannot update the universe. The universe grew to 541 instruments (full S&P 500).
    3. Incremental Tiingo appends were not re-anchored, although adjusted closes are rescaled whenever a dividend occurs after the stored history.
  - ADR-030 left open whether Alpaca `adjustment=all` is an acceptable total-return source (reconciliation R1, `MARKET_DATA_RESEARCH.md` §7).
- **Evidence (R1):**
  - Reproduce with `experiments/recon_alpaca_tiingo.py`; output in `artifacts/experiments/recon_alpaca_tiingo.json`.
  - Thirteen series (SPY, AGG, TLT, HYG, VNQ, GLD, QQQ, KO, JPM, XOM, O, NVDA, AAPL) compared over 2016-01-04 to 2026-11-27.
  - **Full window: fails.** Alpaca's adjusted daily bars disagree with Tiingo on 9–19 March 2020; for example, SPY on 2020-03-12 is −6.93% (Alpaca) against −9.57% (Tiingo). AGG's daily-return correlation is 0.963. A full-window gate is not met.
  - **Since 2021-01-04, anchor-normalised: 12 of 13 pass.** Median |close difference| is 0.000–0.019%, daily-return correlation ≥ 0.99988, and no day differs by more than 0.5%.
  - The exception is O (Realty Income): correlation 0.9976, with one day over 0.5%. That day is the November 2021 Orion Office REIT spin-off, which Alpaca's `all` adjustment does not treat as Tiingo does.
  - CAGRs since 2016 agree within 0.1 percentage point except O (6.73% vs 6.42%).
- **Decision:**
  1. **History.** Tiingo total-return histories already stored are kept. Instruments without stored history load Alpaca `adjustment=all` (SIP feed) from **2021-01-04**, labelled `split_dividend`. Pre-2021 Alpaca adjusted bars are never stored.
  2. **Daily updates.** All stock and ETF symbols are updated through Alpaca's multi-symbol batch endpoint (up to 200 symbols per call; Alpaca's free limit is 200 calls/min). Each incremental fetch re-requests the last stored session (the *overlap*) and scales the new bars by `stored_close / provider_close(overlap)`. This keeps every provider-reported daily return exactly, including a dividend on the first new day. If the provider has no overlap bar, nothing is written and the symbol is recorded as unavailable; nothing is guessed.
  3. **Schedule.** Ingestion runs hourly (minute 40) and once shortly after start-up. A series already at the last settled session makes no provider request.
  4. **Provenance.** A series continued through the chain names both providers (`tiingo+alpaca`), shown as "Tiingo and Alpaca".
- **Known limitations (disclosed, not hidden):**
  - Alpaca's adjusted closes are rounded to the cent. A daily return is therefore exact only to about ±0.5¢ / price (≈ ±0.007% for a $76 ETF); for example, HYG on 2026-11-30 shows 0.00% where the raw close moved +0.01.
  - Spin-offs are not adjusted as Tiingo adjusts them (O above). A future spin-off on a chained day shows as a price drop.
  - The March 2020 discrepancy means Alpaca-only histories start in 2021. Instruments loaded only from Alpaca therefore have about six years of history, which ADR-031 headline experiments must respect (they run on Tier C histories from Tiingo).
- **Alternatives rejected:**
  - **Tiingo only:** cannot update 541 symbols within 50 requests/hour, and buying the Power plan is not authorised.
  - **Alpaca `split` (price return):** dividend payers lose their yield (SPY CAGR 12.54% vs 14.35% total return), which ADR-031 refuses for optimisation.
  - **Refetching full history daily to avoid chaining:** wasteful, and it moves stored history without review.

## ADR-033: Cash is riskless in estimation; James–Stein toward an equal-Sharpe target; minimal-cash frontier portfolios
- **Status:** Accepted (2026-12-01). Implemented in `backend/src/quantara/analytics/estimation.py` (`estimate(riskless=..., risk_free=...)`, `james_stein_means`, `equal_sharpe_target`, `riskless_aware_covariance`), `portfolio/optimize.py` (`_Constraints.with_minimal_cash`) and `portfolio/whatif.py` (`_strategies`). Tests are in `backend/tests/test_optimization.py`.
- **Context:** A user reported a suggested portfolio that was 80.7% cash with a 12.45% expected return and 2.38% volatility. The audit reproduced it (80.8% cash, 12.36%, 2.37%; a second portfolio showed 64.6% cash with a Sharpe ratio of 4.19) and found three errors:
  1. Cash was estimated like a risky asset. James–Stein pulled its mean toward the risky assets' average, and Ledoit–Wolf's scaled-identity target gave it variance and covariance it does not have.
  2. After fixing (1), the grand-mean James–Stein target with full shrinkage gave every risky asset the same expected return (AGG "expected" to earn 22.6%).
  3. Frontier portfolios (safer, efficient, equal, even-risk) could hold any amount of cash, because nothing tied the cash share to the investor's goal. By two-fund separation (Tobin 1958) the cash share is the investor's risk choice, made by the utility ("fit") portfolio, not by the frontier portfolios.
- **Decision:**
  1. Cash's expected return is $r_f$ (DGS3MO over the estimation window); its variance and covariances are exactly zero; it is never shrunk.
  2. James–Stein shrinks toward $t_i = r_f + \bar S\sigma_i$ (equal Sharpe), positive-part and heteroscedastic (FINANCIAL_MODELS §3.3). This is labelled a Quantara modelling assumption.
  3. Frontier portfolios hold the least cash the limits allow: cash ≤ max(cash floor, 1 − the largest feasible risky weight, found by a linear programme). The utility portfolio chooses its own cash share through risk aversion λ.
  4. Walk-forward backtest strategies optimise the risky part only; cash keeps the investor's share. Scenario shocks use the riskless-aware covariance.
- **Evidence after the fix (same data, same day):**
  - "Family savings" (Balanced, 15% volatility cap): fit 3% cash, 19.7% expected return, 15.0% volatility; safer 6.6% volatility; efficient has the highest Sharpe ratio (1.17).
  - Known-answer tests: the tangency portfolio matches the closed form $w \propto \Sigma^{-1}(\mu - r_f)$ ([1/3, 2/3, 0]); min-variance gives [0.2, 0.8, 0]; utility with λ = 3 splits 50/50 between cash and the risky asset (expected return 0.05, volatility 0.10, Sharpe 0.3).
  - EXP-01 and EXP-05 were re-run; see `artifacts/experiments/RESULTS.md`. Cash-dominated walk-forward results disappeared (O1 min-variance was 2.9% CAGR at 1.3% volatility, now 2.5% at 5.6%).
- **Consequences:** Expected returns remain *estimates from past prices*, not forecasts, and the UI says so. The equal-Sharpe target is a prior; EXP-03 (estimator comparison) has not been run, so no out-of-sample advantage is claimed.
- **Alternatives rejected:** keeping the grand-mean target (fails the bond case above); historical means without shrinkage (very high estimation error); a CAPM-implied prior (needs an equity-premium assumption the investor would have to confirm).

## ADR-034: Asset-class expected-return priors with a Bayesian blend (supersedes ADR-033 item 2)
- **Status:** Accepted (2026-12-02). Implemented in `backend/src/quantara/analytics/priors.py` and `portfolio/optimize.py` (`_estimates`); parameters in `backend/knowledge/policies/estimation.yaml` (version 2.0.0, labelled "Quantara policy assumption"). Tests: `backend/tests/test_priors_lookthrough_finance.py`, `test_optimize_policy.py`.
- **Context:** The Growth regression portfolio (AAPL 55 / VEA 15 / QQQ 15 / AGG 10 / GLD 5) received a "best fit" of GLD 47.8 / QQQ 37.2 / AAPL 15. The equal-Sharpe James–Stein target with full shrinkage gave gold a stock-like 17.1% expected return and bonds 8.2% (`docs/ADVISOR_AUDIT.md` §19).
- **Decision:** Prior per asset class: equity and real estate $r_f + \max(\beta,0)\cdot ERP$ with β to SPY on the same window; bonds the stored Treasury yield of a matching maturity when fresh; commodities and crypto $r_f$ plus a premium of 0 by default. Each prior is blended with the window's historical mean by precision, $\mu_i = (p_i/\tau_c^2 + h_i/se_i^2)/(1/\tau_c^2 + 1/se_i^2)$ with $se_i = \sigma_i/\sqrt{T}$. Every run reports a sensitivity table (prior only, half or double trust in history, history only). The cash rate is the latest stored DGS3MO observation; no current rate is invented.
- **Evidence:** EXP-11 (point-in-time walk-forward, 2019–2026): next-12-month RMSE 15.0% (CP) vs 17.4% (historical) and 16.9% (James–Stein); average commodity weight 44% → 3–4%; higher Sharpe ratios but every 95% interval includes zero, so no performance gain is claimed. After the change the Growth case's best fit is QQQ 38.5 / VEA 36.1 / AGG 14.8 / AAPL 8.2 / cash 2.4.
- **Consequences:** Results depend on assumed parameters (ERP 5%, τ per class), chosen after the period tested. Bond priors ignore credit spreads and inflation compensation.
- **Alternatives rejected:** full Black–Litterman (needs market-cap weights Quantara does not have for ETFs and crypto); keeping equal-Sharpe shrinkage (fails the Growth case).

## ADR-035: Policy limits for commodities, growth share and cash; look-through for S&P 500 trackers
- **Status:** Accepted (2026-12-02). `backend/knowledge/policies/risk_limits.yaml` 1.3.0; `portfolio/lookthrough.py`; `portfolio/optimize.py` (`_policy_constraints`, `_reach`, `_explain_cvx`).
- **Decision:** Per-profile `commodity_max`, `growth_min` (applied to "best fit" and "best return for the risk") and `cash_max`. Single-company and sector limits count holdings inside S&P 500 trackers by index weight (`knowledge/reference/sp500.json`); other funds are reported as unknown indirect exposure, never estimated. When the candidates cannot reach the growth minimum or must hold more cash than the cap, the limit is reduced to the exact LP optimum and the investor is told. Genuine conflicts among optimiser-only limits are explained by a deletion filter (minimal conflicting set plus the least change to each limit); CSP conflicts keep QuickXplain.
- **Consequences:** The CSP stage sees only the direct part of look-through limits. The optimiser has no effective-holdings constraint, so the diversification rule can still fire on a suggestion (EXP-05).

## ADR-036: Advisor 2.0 — evidence memory, typed visual blocks, structured grounding, streaming
- **Status:** Accepted (2026-12-02). `backend/src/quantara/copilot/` (`prompts.py`, `evidence.py`, `blocks.py`, `grounding.py`, `service.py`), `api/routers/advisor.py`. Prompt `advisor-prompt-2.0.0`; 1.0.0 kept for comparison.
- **Decision:** (1) Every tool result becomes evidence (E1, E2…) held server-side per conversation, bound to its user, expiring after `COPILOT_MEMORY_TTL_MINUTES`, deletable, invalidated when its portfolio changes. (2) The model places `[[viz VIEW E#]]` markers; Quantara draws every visual from evidence data and drops invalid markers. (3) Structured grounding with one repair turn, then removal of unsupported sentences. (4) SSE with acknowledgement, real tool progress, final verified answer and cancellation; no unverified draft text is streamed.
- **Evidence:** live evaluation in `artifacts/advisor_eval/` and `docs/ADVISOR_AUDIT.md` §B9.
- **Consequences:** Memory is lost on restart and is per server process (acceptable under ADR-029's single instance).

## ADR-037: Self-service investor accounts, onboarding and per-user settings on the existing auth system
- **Status:** Accepted (2026-12-03). `governance/auth.py` (`register`, `change_password`, `issue_reset`, `confirm_reset`), `api/routers/auth.py`, `account/` (`models.py`, `service.py`, `mail.py`), `api/routers/account.py`, migration `0005_accounts` (additive). Frontend: `/welcome`, `/register`, `/forgot-password`, `/reset-password`, `/onboarding`. Tests: `backend/tests/test_accounts.py`, `frontend/e2e/accounts.spec.ts`.
- **Context:** A class of about eight people needs to create accounts, keep personal data on the server and start with guidance. The repository had no Supabase configuration; ADR-027 already provides sessions, CSRF and throttling.
- **Decision:** Extend ADR-027 rather than add a second identity provider. Public registration always grants `investor` only; staff roles come from the CLI. Optional class code, configurable per-IP sign-up limit, single-use one-hour reset tokens stored as SHA-256 (email when SMTP is configured, otherwise an operator CLI link). Onboarding reuses the backward-chaining profiling consultation and stores progress, goal and theme in `user_settings`; advisor chats move from browser storage to `advisor_conversation` (display history only, never evidence).
- **Consequences:** No email verification (no mail service is assumed); the class code limits who can register. Counters for sign-up limits use the audit log.
- **Alternatives rejected:** Supabase Auth or another hosted identity service (a second user store to keep in sync with roles, records and pseudonyms); invitation-only accounts (more work for the instructor).

## ADR-038: Installable web app with a static-only service worker
- **Status:** Accepted (2026-12-03). `frontend/public/manifest.webmanifest`, `public/sw.js`, `public/offline.html`, `public/icons/`, `src/lib/pwa.ts`, `src/components/shell/pwa.tsx`; policy test `src/lib/sw-policy.test.ts`.
- **Decision:** Cache only public static files. Never cache API responses, prices, portfolios, conversations or the HTML shell; offline navigations show a page that says analysis needs a connection. A new version is applied only after the user accepts it.
- **Consequences:** No offline analysis; this is intended (CLAUDE.md rules 1 and 6). The first visit installs the worker without reloading the page.
- **Alternatives rejected:** a framework-generated worker with runtime API caching (would risk stale prices and private data on shared devices).

## ADR-039: Classroom hosting on one small VM
- **Status:** Accepted as the plan (2026-12-03); not deployed. `docker-compose.yml` (`public` profile with Caddy), `deploy/Caddyfile`, `scripts/backup-db.sh`, `docs/DEPLOYMENT.md`.
- **Decision:** One VM runs PostgreSQL, the single Quantara instance (ADR-029) and Caddy for HTTPS. If managed Postgres is preferred, use Supabase's session-mode pooler or a direct connection, because the transaction pooler drops session-level advisory locks. Shared AI use is limited server-side (per-user rate, one answer at a time, site concurrency, per-user daily answers and a site daily budget that falls back to guided mode).
- **Consequences:** No high availability; nightly `pg_dump` backups. Market-data licences (Tiingo "may not display or share") must be resolved before other people use a deployment (`docs/DEPLOYMENT.md` §10).

## ADR-040: Product design overhaul: navy frame and paper sheet, Portfolio Studio, quiet freshness
- **Status:** Accepted (2026-12-03). Not yet committed; awaiting the owner's review. Shell: `frontend/src/components/shell/{app-shell,sidebar,top-bar,mobile-nav}.tsx`, `components/brand/nav-icons.tsx`; Studio: `routes/_app/portfolios.new.tsx`, `components/studio/`, `lib/allocation.ts` (+ tests), `e2e/studio.spec.ts`; visualisations: `components/viz/portfolio-viz.tsx`; freshness: `components/data/{data-status,metric}.tsx`, `backend/src/quantara/data/providers.py`, `portfolio/diagnosis.py`, `monitoring/service.py`, migration `0006_alert_resolved`, policy `risk_limits.yaml` 1.4.0.
- **Decision:**
  - The app sits on a navy *frame*: header, side rail and the public pages' cover. The page content sits on a paper *sheet* that scrolls on its own on larger screens. Navigation uses a custom icon set with outline and filled (active) forms. Section titles are serif and sentence case, with no tracked capitals.
  - Portfolio construction is a Studio: a searchable library (drag and drop on pointer devices, + buttons for touch and keyboard), an allocation ring, and per-holding slider, steppers and exact entry. A change to one holding never alters another. Whole-mix actions (split evenly, fill or scale to 100%) are named before they run. Undo is available.
  - The Studio's draft check calls the existing risk preview only when the mix is complete and has settled for about 0.7 s. It is labelled "Draft check, not saved". Creating still produces a proposal that needs approval.
  - Freshness is fixed at the root:
    - Alpaca's free plan refuses SIP data from the last 15 minutes, so daily-bar requests cap `end` outside that window.
    - A price is "materially" out of date only at `general.stale_material_sessions` (2) or more completed sessions behind (policy assumption).
    - Stale-price alerts close themselves (`resolved`) once prices catch up.
    - The interface shows a quiet closing date instead of "Stale" badges and warning triangles. Material issues are stated once, beside the analysis they affect; methodology notes sit in a closed "About this analysis" disclosure. Replay and cached values keep their badges.
  - The monitor no longer raises the volatility finding (RSK-FIT-001) a second time beside its own risk-band alert.
- **Consequences:**
  - Correctness is unchanged: every figure still carries its source and date in its tooltip, and old data is still dated rather than presented as current.
  - Older open stale alerts close the next time the monitor runs for that user.
  - The e2e suite was updated for the new labels ("Search investments, pages, help", the Studio flows).
  - Not tested on physical devices; browser emulation only.
- **Alternatives rejected:**
  - Incremental polish of the card-grid layout (the owner judged it below expectations).
  - Sending a risk request on every slider movement (wasteful, and it would flicker).
  - Auto-rebalancing other holdings when one changes (silently changes choices the investor did not make).
  - Hiding freshness entirely (would break CLAUDE.md rule 6).


## ADR-041: Cash only when the investor holds or chooses it; broad funds instead of forced cash
- **Status:** Accepted (2026-12-03). Implemented in `backend/src/quantara/portfolio/optimize.py` (`optimize`, `_optimize_once`, `_policy_constraints`), policy `risk_limits.yaml` 1.5.0 (`diversifiers`), and a CSP fix in `csp/core.py`. Tests: `test_optimize_policy.py` (`test_cash_never_exceeds_its_cap_broad_funds_are_considered_instead`, `test_cash_is_never_added_when_not_held`, `test_single_stock_portfolio_is_diversified_without_cash`, `test_excluding_held_cash_drops_its_minimum`) and `test_csp.py` (`test_a_one_member_group_minimum_holds_with_propagation`).
- **Context:** The owner saw suggestions with up to 30% cash. CASH was always added to the candidates (`wanted = [*current, *add, CASH]`). The profile's cash minimum then forced it in, and the cash maximum was raised when the other limits could not add up to 100%: "Crypto core" on Balanced was 95.5% cash.
  - On "Family savings" (Balanced), 26.2% cash was not caused by any limit. It is the utility portfolio's capital-allocation choice: λ = 4, the risky part's estimated excess return of about 5.1% and its volatility of about 13.1% give y* = 0.051 / (4 × 0.131²) ≈ 0.74, so about 26% stays riskless (Tobin 1958).
  - Excluding cash moved that share mostly into AGG: 8.4% expected return at 10.7% volatility, against 8.1% and 9.7% with cash. The Sharpe ratio was about the same.
- **Decision:**
  1. CASH is a candidate only when the portfolio holds it or the investor adds it. When it is held, the profile's `cash_min` and `cash_max` apply as written; excluding it also drops its minimum. The cash maximum is never raised.
  2. When the investments considered cannot meet the limits, or the portfolio holds only cash, the optimiser runs again with the policy's `diversifiers` (VTI, VEA, AGG, SHY, IEF, GLD; a Quantara policy assumption), filtered to investable funds with prices. Every option is solved under the same limits and risk-checked, and a note names the funds considered and used. If that still fails, the wider run's conflict explanation is shown and nothing is added.
  3. One recommendation record is written per request, holding the request that produced the result (including the funds added).
  4. CASH stays as the riskless asset inside the engines: the risk-free rate, Sharpe ratios, the CML, backtests and scenarios are unchanged. Saved portfolios that hold cash are unchanged.
  5. The Studio starter "Steadier mix" no longer pre-fills cash.
- **CSP fix found on the way:** with propagation (A5/A8), the value just assigned was never checked against its own constraints, so a one-member group minimum ("cash at least 3%") could end at zero. The search now checks it before forward checking or arc consistency.
- **Consequence:** a holder of cash can still see a larger cash share in "best fit" (Family savings, Balanced: 26.2%; Careful: 50%, its cap), because risk aversion λ chooses it. To avoid that, the investor can exclude cash on the Improve page. Calibrating λ against the profile's volatility band is left open.
- **Rejected:**
  - Removing CASH from the engines. It would break the risk-free asset, the Sharpe ratio, the CML and two-fund separation.
  - Silently using a T-bill fund (SGOV/BIL) as "cash by another name".
