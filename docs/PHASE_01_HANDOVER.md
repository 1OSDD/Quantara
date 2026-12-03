# Phase 01 Handover: Quantara

| | |
|---|---|
| **Document purpose** | A single, self-contained summary of Phase 01 (research, planning, architecture), written so that an independent architect can review the decisions without first reading all 16 planning files. |
| **Status** | Phase 01 complete. **Nothing has been implemented.** There is no application code, no scaffold, no installed dependency, no database, and no commit. |
| **Date** | 2026-11-30 |
| **Next step** | Phase 02 (roadmap P0) starts only after explicit user approval. |
| **Authority** | Where this summary and a detailed doc disagree, the detailed doc wins. Fix this file when that happens. |

**Labels used in this document:**

| Label | Meaning |
|---|---|
| **[V]** | Verified on 2026-11-30 against an official source (URL in `docs/REFERENCES.md` §4) |
| **[S]** | Search-level only: found in search results or third-party pages, not confirmed on the official page |
| **[U]** | Unknown: not stated by the provider; a P0 spike is required |
| **Assumption** | A design assumption that has not been tested |
| **Policy** | A Quantara policy assumption (ADR-025), not an industry standard |
| **Planned** | A design target. It does not exist yet. |

Everything described below as a component, engine, page, test or experiment is **planned**. No experiment has been run, so no result exists.

---

## Contents

1. Executive summary
2. Final architecture
3. Technology stack
4. Product scope
5. Academic coverage and traceability
6. Market data decisions and verified limitations
7. Financial models and algorithms
8. Agents, knowledge representation, inference engine and CSP
9. AI Copilot and governance architecture
10. UI/UX direction
11. Implementation roadmap and acceptance criteria
12. Unresolved decisions, risks, blockers and assumptions
13. Guidance for the independent reviewer
14. Documentation files created

---

## 1. Executive summary

**What Quantara is.** A Hybrid Agentic Intelligent Decision Support System (IDSS) for US investment research, portfolio construction, risk analysis and monitoring, built for ICS 487 at KFUPM. It has two faces:
- **Investor Experience:** markets, profiling, portfolio building, risk, optimisation, scenarios, backtests, monitoring, and a copilot.
- **Intelligence Inspector:** the real traces behind every recommendation, including facts, rule firings, proof trees, CSP search trees, solver diagnostics, agent messages and decision records.

**Its hybrid character** combines four kinds of decision support (KR p4–10):

| Kind | Realised by |
|---|---|
| Data-driven | Validated market data with provenance and freshness |
| Model-driven | Deterministic financial engines |
| Knowledge-driven | Production rules, frames, semantic network, scripts, forward and backward chaining |
| Agentic | Six cooperating agents plus one LLM copilot |

**The non-negotiable design principles** (from `CLAUDE.md`):
1. **No fabricated data.** Every number comes from a deterministic engine run on real data, and carries its source, timestamp and freshness state.
2. **The LLM never computes numbers and never changes state.** It explains and proposes structured intents only. The system is fully functional with the LLM switched off.
3. **Human approval for every persistent portfolio change.** There is no trade execution, ever.
4. **Pure engines.** They take explicit inputs and return results plus traces, with no I/O. Each is test-first.
5. **Rule thresholds are versioned policy,** labelled "Quantara policy assumption".
6. **Honesty.** No claims of compliance, guaranteed returns, or features that do not exist.

**The main deviations from the original brief and proposal,** each argued in `docs/DECISIONS.md`:
- **Six agents plus the Copilot, not eight.** Scenario, Backtest and Explanation are services, because they have no goal, state or policy of their own (ADR-008).
- **A custom Python rule engine, not Prolog.** The lectures do not teach Prolog syntax, and traces must be inspectable (ADR-006).
- **Vite + React, not the proposal's Streamlit** (ADR-003).
- **Live quotes are IEX single-venue,** labelled as such. No free plan offers consolidated real-time US quotes (ADR-012, ADR-015).
- **The CML is drawn as the lending segment only** by default (ADR-018).
- **No price-prediction ML** (ADR-026).

---

## 2. Final architecture

Full detail is in `docs/ARCHITECTURE.md`. The decisions are ADR-001, 004, 017, 019, 020 and 021.

### 2.1 Architectural goals, in priority order

1. Correctness
2. Inspectability
3. Governance by construction
4. Graceful degradation (works without the LLM; explicit states when a provider fails)
5. Simplicity
6. Parallel development

### 2.2 Style

A **modular monolith**:
- **One FastAPI process** hosts the REST API, the agents, APScheduler jobs, SSE fan-out and a single upstream Alpaca WebSocket.
- **PostgreSQL 16** is the only datastore. There is no Redis and no message broker.
- **The React SPA** is built as static files and served by the backend in production.

**Rationale.** One team, a bounded data volume (about 600 instruments of daily bars), and a strong need for transactional consistency between proposals, approvals and decision records. Microservices would add operational cost with no benefit at this scale.

### 2.3 Layers

The eight layers merge the two layer diagrams taught in the course: KR p3 (Data management, Model management, Knowledge base, UI) and AG p8 (Data, Model, Knowledge, Decision, Action, Governance).

| Layer | Responsibility | Main modules |
|---|---|---|
| L1 Data | Provider adapters, normalisation, validation, calendar, freshness, provenance, ingestion | `data`, `universe` |
| L2 Model | Pure financial engines: estimation, metrics, optimisation, scenarios, backtests | `analytics`, `optimization`, `scenarios`, `backtest` |
| L3 Knowledge | Fact base, rule DSL, inference engine, frames, semantic network, scripts, resolution, case base | `knowledge`, `cbr` |
| L4 Decision | CSP solver, alternative generation, utility and MCDA ranking, explanation assembly | `csp`, `agents/opt`, explanation service |
| L5 Action | Proposals, approvals, portfolio versions, alerts. No brokerage. | `portfolio`, `monitoring` |
| L6 Governance | RBAC, policies, hash-chained decision records, audit, data-quality registry, LLM privacy filter | `governance` |
| L7 Agent coordination | Blackboard, typed messages, plan library, the agents | `agents`, `copilot` |
| L8 UI | Investor Experience and Intelligence Inspector | `frontend/` |

### 2.4 Module boundaries

These are enforced by import-linter in CI.

| Module | May import |
|---|---|
| `core` | — |
| `data` | `core` |
| `universe` | `core`, `data` |
| `analytics`, `csp` (pure) | `core` (types only) |
| `optimization`, `scenarios` (pure) | `analytics` |
| `backtest` (pure) | `analytics`, `optimization`, `csp` |
| `knowledge` (engine is pure) | `core` |
| `cbr` | `analytics`, `knowledge` |
| `governance` | `core` |
| `portfolio` | `core`, `governance`, `universe` |
| `agents` | engines, `data`, `universe`, `governance` |
| `copilot` | `agents`, `governance`, engines (through tools only) |
| `monitoring` | `agents`, `portfolio` |
| `api` | everything above |

**Purity rule.** The engines (`analytics`, `optimization`, `csp`, `scenarios`, `backtest`, `knowledge.engine`) may not import `data`, `api` or the DB session. All inputs are explicit, which is what makes them golden-testable and reproducible from a decision record.

### 2.5 Data model

There are 39 tables, listed in `docs/ARCHITECTURE.md` §5.2. Primary keys are UUIDv7, every table has timestamps, and every user-owned table has a `user_id` used as the isolation key.

| Group | Tables |
|---|---|
| Market data | `instrument` (type ∈ EQUITY/ETF/CRYPTO_SPOT/INDEX/RATE/CASH, `investable`, `tracks`, `sector_source`, tier C/S/X), `price_bar_daily` (PK instrument, session, provider; `adj_basis`, `dq_status`), `corporate_action`, `rate_observation` (with `vintage`), `etf_holding`, `reference_data` (for example effective duration), `fundamental_fact`, `provider_health`, `rate_budget`, `data_quality_check`, `dataset_snapshot` (immutable; referenced by analytics and decision records) |
| Users and portfolios | `app_user` (argon2id, `pseudonym_id`), `session`, `investor_profile` (versioned, with tolerance, capacity and final class), `watchlist`, `watchlist_item`, `portfolio`, `portfolio_version`, `holding` (weights sum to 1, enforced by trigger and domain model), `constraint_set` (JSON-Schema-typed), `proposal` (draft/pending/approved/rejected/expired/superseded), `approval` |
| Intelligence and governance | `knowledge_artifact` (content hash, status), `rulebase_release`, `decision_session` (pins snapshot, rulebase, policy and estimation config), `agent_message`, `agent_step`, `inference_trace`, `csp_run`, `optimization_run`, `decision_record` (append-only, hash-chained), `audit_event`, `alert`, `feedback`, `learning_update`, `cbr_case`, `chat_session`, `chat_message` (with grounding report and cost), `job` |

### 2.6 API and contracts

- **Style.** REST under `/api/v1`. The OpenAPI 3.1 spec is generated by FastAPI, and the TypeScript client is generated from it (`openapi-typescript` and `openapi-fetch`). The generated client is the contract between the backend and frontend tracks.
- **Wrapped metrics.** Every metric value travels as `{value, unit, as_of, freshness, source{dataset_snapshot, provider}, warnings[]}`. The frontend's `<Metric>` component refuses to render a bare number in a metric slot (FR-GLB-01).
- **Long work** (optimisation with bootstrap, backtests, ingestion) runs as `job` rows with SSE progress.
- **Errors.** RFC 9457 problem+json with a domain `code`. The families are:
  - `DATA_*`
  - `MODEL_*`, for example `MODEL_NO_POSITIVE_EXCESS_RETURN`
  - `CSP_*`, where `CSP_BUDGET_EXHAUSTED` is deliberately distinct from `CSP_INFEASIBLE`
  - `KB_*`
  - `GOV_*`, for example `GOV_PROPOSAL_STALE`
  - `LLM_*`
- **Idempotency.** Proposal approval and job creation use `Idempotency-Key`.
- **Representative endpoint groups:**
  - auth, market and instruments, `stream/quotes` (SSE), watchlists
  - profile consultation (start, answer, explain)
  - portfolios (analyze, impact), risk (diagnose, why-change), optimize (frontier, `csp/solve`, `csp/explain-infeasibility`)
  - scenarios, backtests, sessions (trace, events), proposals (approve, reject), alerts (feedback), copilot sessions and messages (SSE)
  - knowledge artifacts and releases, governance (decision records, chain/verify, policies, data quality, validation results, audit), data sources, jobs

### 2.7 Events

- **Browser transport** is SSE (ADR-020). WebSockets to the browser are not needed: traffic is server-to-client only.
- **One upstream Alpaca IEX WebSocket** is managed server-side. It is subject to the free-plan limit of 30 symbols [V].
- **An in-process event bus** fans events out to SSE subscribers, agents and job listeners.

### 2.8 Security boundaries

- **The browser is untrusted.** It authenticates with a server-side session cookie (httpOnly) protected by a CSRF token (ADR-027).
- **Secrets stay on the server.** API keys live in a gitignored `.env` and never reach the browser, logs or the LLM.
- **Row isolation.** Every query is scoped by `user_id` through a repository layer, and an IDOR test suite runs in CI.
- **External content is data, never instructions.** That covers LLM output and provider text. It can never cause a state change: tools can only create proposals.

### 2.9 Deployment

| Environment | How |
|---|---|
| Local development (Windows) | `docker compose up -d db`; `uv run fastapi dev`; `pnpm dev` with a Vite proxy |
| Local demo | `docker compose up` with the app image and the database. A watermarked `REPLAY` mode is the network-failure fallback. |
| Private cloud (later) | The same image on one VM or PaaS, with managed Postgres, TLS at a reverse proxy, and platform-managed secrets |
| Public | Not planned. Gated by data licensing (ADR-012, ADR-013), security and privacy. |

**Image.** A multi-stage build: Node builds the SPA, uv installs the Python wheels, and a slim runtime runs as a non-root user.

> **Single-instance constraint (R12; resolved in design by ADR-029).**
> - v1 runs exactly **one** app instance, enforced by a Postgres advisory-lock singleton guard. A second instance exits.
> - The scheduler, upstream stream, event bus and job runner sit behind interfaces.
> - A scale-out path is recorded but not built: `api` replicas plus one `worker`, with an event bus over `LISTEN/NOTIFY` and no Redis.
> - ADR-021 is amended accordingly.

---

## 3. Technology stack

| Concern | Choice | ADR | Status |
|---|---|---|---|
| Language (engines) | Python 3.12 via `uv` | 002, 023 | **Provisional.** P0 verifies Windows wheels for CVXPY, Clarabel and scikit-learn. The local machine has Python 3.14. |
| API | FastAPI, Pydantic v2 | 001 | Accepted |
| ORM and migrations | SQLAlchemy 2, Alembic | 004 | Accepted |
| Database | PostgreSQL 16 (Docker; a native fallback is documented) | 004 | Accepted |
| Numerics | NumPy, pandas, SciPy | 002 | Accepted |
| Convex optimisation | CVXPY with the Clarabel solver | 005 | Accepted; Windows availability checked in P0 |
| Machine learning | scikit-learn (Ledoit–Wolf, hierarchical clustering, kNN for case-based reasoning) | 026 | Accepted; no price prediction |
| Rule engine | Custom Python: YAML DSL, forward, backward and abductive chaining | 006 | Accepted |
| CSP solver | Custom Python, instrumented algorithms A0–A8 | 007 | Accepted; OR-Tools only as an optional benchmark |
| Agents | Custom blackboard; no framework | 008, 009 | Accepted |
| LLM | OpenRouter via the OpenAI-compatible SDK; model set in configuration | 010, 011 | Accepted; model choice Provisional until EXP-08 (P6) |
| Scheduling | APScheduler (in-process, singleton duty) | 001, 029 | Accepted; single instance (§2.9) |
| Market calendar | `exchange_calendars` (XNYS) | — | Search-level only; verified in P0 |
| Logging | structlog (JSON) | — | Accepted |
| Frontend | Vite, React, TypeScript, TanStack Router and Query, Tailwind, shadcn/ui (Radix) | 003 | Accepted |
| Charts | TradingView Lightweight Charts (time series; Apache-2.0, attribution required); Apache ECharts (frontier, heatmaps, treemaps, CSP tree) | 024 | Accepted |
| Diagrams | Mermaid in Markdown (editable, versioned; export to draw.io for the Word report) | 022 | Accepted |
| Tests | pytest, hypothesis, PyPortfolioOpt (test oracle only), Vitest, Playwright, axe-core | — | Accepted |
| Code quality | ruff, mypy (strict on engines), ESLint, Prettier, import-linter, gitleaks | — | Accepted |
| CI | GitHub Actions | — | Accepted |
| Authentication | Server-side sessions, argon2id, CSRF | 027 | Accepted |

**Rejected alternatives,** each recorded in `docs/DECISIONS.md`:

| Alternative | Reason |
|---|---|
| Streamlit (from the proposal) | Ceiling too low for the required UI quality |
| Next.js | Server-side rendering is unnecessary behind a login, and it adds a second server |
| Microservices, Redis, Kafka | Operational cost without benefit at this scale |
| LangChain, LangGraph, other agent frameworks | Hide control flow; the loop is simple |
| Prolog, experta, CLIPS | Prolog syntax is not taught, and traces are harder to inspect; experta is unmaintained |
| OR-Tools as the main CSP solver | Would hide the very algorithms the course asks us to demonstrate |
| Plotly | Heavy, and looks generic |
| yfinance | Unofficial scraping, with terms-of-service and reliability risk |
| Price-prediction models | Not credible from the data available; we estimate risk instead (ADR-026) |

---

## 4. Product scope

Full detail is in `docs/PRODUCT_SPEC.md`.

**Personas:**
- a self-directed investor (primary)
- an experienced investor improving an existing portfolio
- the course instructor or evaluator, who inspects the intelligence
- the knowledge engineer (a team member role)
- the auditor

**Scope tiers (MoSCoW):**

| Tier | Content |
|---|---|
| Must | The core product and course coverage needed for a complete, defensible system |
| Should | HRP, Black–Litterman, TOPSIS, the screener, ETF overlap detection, risk-change abduction, KB authoring UI, decision re-run, a usability study, row-level security as a second line of defence |
| Could | Shariah screen (approximate), Prolog export of the rule base, OR-Tools reference in EXP-04, SAR display currency, Arabic localisation, OpenTelemetry |
| Won't (now) | Shorting, leverage beyond the textbook CML toggle, options, trade execution, tax optimisation, non-US markets (except optional international ETFs), price forecasting, social features |

**Functional requirements.** There are 112 distinct FR IDs, counted from `docs/PRODUCT_SPEC.md` on 2026-11-30. Each has a priority and acceptance criteria.

| Area | Prefix | Count | Examples |
|---|---|---|---|
| Global | FR-GLB | 7 | Freshness on every value; no fabricated data; disclaimers; works with the LLM off; responsive and WCAG 2.2 AA; multi-user isolation; performance targets |
| Market Explorer | FR-MKT | 9 | Search, asset detail, watchlists, live IEX, screener (Should), asset-addition impact |
| Profiling | FR-PRO | 6 | Backward-chaining consultation, "why are you asking?", tolerance vs capacity, contradiction detection |
| Portfolio builder | FR-PFB | 10 | CRUD, versions, holdings validation, locks |
| Risk | FR-RSK | 11 | Metrics, contributions, VaR/CVaR, rule findings with "Why?", look-through, risk-change abduction |
| Optimisation | FR-OPT | 14 | O1–O9, frontier, CML, constraints, diagnostics; FR-OPT-12 "estimates, not forecasts" |
| CSP | FR-CSP | 5 | Discrete allocation, algorithm choice, counters, search tree, infeasibility explanation and relaxations |
| Scenarios | FR-SCN | 5 | Shock propagation, rate shocks, historical replays, custom shocks |
| Backtesting | FR-BKT | 6 | Walk-forward, costs, point-in-time guard, benchmarks |
| Monitoring | FR-MON | 6 | Scheduled checks, alerts, feedback, bounded learning |
| Copilot | FR-CPL | 6 | Tool use, grounding markers, proposals, "what was sent" |
| Inspector | FR-INS | 9 | Session timeline, working memory, rule firings, proof trees, CSP explorer, solver diagnostics |
| Knowledge base | FR-KB | 5 | Browse rules, frames, semantic network, scripts; versioned releases |
| Governance | FR-GOV | 9 | Decision records, chain verification, policies, data quality, validation results, LLM panel |
| Data sources | FR-DAT | 4 | Provider health, rate budgets, licences, attribution |

**Global performance targets** (FR-GLB-07, Should; these are estimates, not measurements):
- p95 API read latency under 300 ms locally
- portfolio analysis under 1.5 s for 30 holdings
- optimisation under 3 s for 60 assets, excluding the bootstrap

**Key journeys** (`docs/UI_UX_SPEC.md` §6):

| Journey | Flow |
|---|---|
| J1 | Onboarding to first portfolio |
| J2 | Improve an existing portfolio |
| J3 | From an alert to a review |
| J4 | Evaluator deep-dive into the Inspector, Knowledge Base and Governance |

**Non-goals:**
- no real-money execution, brokerage linking or order routing
- no regulatory suitability determination
- no price predictions or "safe asset" labels
- no paid data without approval
- private deployment by default

---

## 5. Academic coverage and traceability

Full detail is in `docs/COURSE_TRACEABILITY.md` and `docs/REFERENCES.md`.

### 5.1 Sources studied

All six files in `references/` were read page by page: 399 PDF pages plus the 12-slide proposal.
- PDFs were extracted with PyMuPDF. poppler is not installed, so pages could not be rendered as images.
- The proposal PPTX was read through its slide XML.

| Abbr. | Source | Pages |
|---|---|---|
| PI | Course project and topic presentation instructions (rubric, report requirements, schedule) | 4 |
| PP | Team 1 proposal | 12 slides |
| INTRO | Week 1 course introduction (objectives, syllabus, IDSS definition, LLM-inside-IDSS on p25) | 37 |
| AG | Intelligent Agents (agentic loop p7, six layers p8, HITL p10, agent types p44–95, risks p98) | 101 |
| KR | Knowledge Representation (IDSS core p3, expert systems p17–21, logic p43–79, rules and chaining p82–104, semantic nets p106–122, frames p123–137, scripts p138–144) | 168 |
| CSP | Constraint Satisfaction (formalism p4–7, backtracking p48, MRV/degree/LCV p49–52, FC p53–77, AC p78–84, local search p85–87) | 89 |

### 5.2 The traceability matrix

There are 126 rows. Each gives the concept, the exact source file and page, its meaning, the Quantara implementation, the component, how it is demonstrated, how it is validated, its priority and its acceptance criteria.

| Section | Rows | Scope |
|---|---|---|
| C-M | 12 | Mandatory project requirements (PI; INTRO grading and report pages) |
| C-O | 8 | Course objectives and learning outcomes (INTRO p9) |
| C-F | 13 | IDSS foundations |
| C-A | 24 | Intelligent agents |
| C-K | 31 | Knowledge representation and reasoning |
| C-C | 20 | Constraint satisfaction |
| C-X | 11 | Syllabus topics without supplied decks (external) |
| C-G | 7 | Ethics, governance and responsible AI (the team's presentation topic) |

**Each row has a class:**

| Class | Meaning |
|---|---|
| M | Mandatory requirement |
| L | Taught in the supplied lectures |
| E | Externally supported: a syllabus topic with no deck, or an extension beyond the slides |
| O | Optional |

**Two rules govern every row:**
- No slide reference is invented. Externally supported items cite a specific external source (`docs/REFERENCES.md` §2).
- Where Quantara goes beyond the slides, the row says so. Examples:
  - AC-3 pseudocode
  - unification
  - recency and refractoriness in conflict resolution
  - QuickXplain
  - FIPA-style performatives
  - bounds-based forward checking for n-ary constraints

### 5.3 Rubric coverage (PI p3)

| Rubric item | Marks | Primary evidence |
|---|---|---|
| Proposing and understanding the decision problem | 9 | Report §1–3, product spec, domain analysis |
| Building the intelligence | 18 | Data platform, KB and inference engine, agents, CSP, optimisation, architecture |
| Supporting the decision | 8 | Explanations, Inspector, Copilot grounding, proposals and approval, demo |
| Validation and communication | 5 | EXP-01..10 and EXP-05b, Governance validation panel, report and slides |

"Building the intelligence" carries 18 of the 40 marks. That is why the KB, CSP and agents, and the evidence for them (traces and experiments), are first-class deliverables and not back-end details.

### 5.4 Pending lecture material

These topics are on the syllabus (INTRO p10), but their decks were not supplied. They are tracked in `docs/REFERENCES.md` §3 and do not block work.

| Topic | Interim external source |
|---|---|
| Uncertainty, probabilistic reasoning, Bayesian decision analysis, value of information | Russell & Norvig; Black & Litterman |
| Machine learning for knowledge extraction | López de Prado; scikit-learn documentation |
| IDSS architecture | KR p3; AG p8; textbook |
| IDSS analysis, design and implementation | Textbook |
| Case-based reasoning | Aamodt & Plaza (1994) |
| Informed search | Russell & Norvig |
| Expert systems (if a separate deck exists) | KR p17–21 |

The course textbook (Sharda, Delen & Turban, 11th ed.) **has not been reviewed**. Cite its chapter numbers only after checking them.

### 5.5 Limitations of the source analysis

- **Raster-only figures could not be read.** Examples: AG p77, the learning-agent diagram, and several KR diagrams. The full list is in `docs/COURSE_TRACEABILITY.md` §10.
- **Slide errata were found and deliberately not propagated:**
  - AG p29: actuators and sensors swapped.
  - AG p33: sensors copied from p29.
  - KR p97: "Forward" used where backward chaining is meant.
  - CSP p26: column constraints repeat the row indices.
  - CSP p56: wrong neighbour text.
  - CSP p63: "A={4}" label.

---

## 6. Market data provider decisions and verified limitations

Full detail is in `docs/MARKET_DATA_RESEARCH.md`; the decisions are ADR-012 to 015.

**User constraint.** Free providers only, with an abstraction that allows a premium upgrade later. Any paid option requires a benefit, limitation and cost explanation, and then the user's approval.

### 6.1 Provider facts

The tags are those defined at the top of this document.

| Provider | Key facts | Role |
|---|---|---|
| **Alpaca (Basic, free)** | IEX real-time only [V]; equity history since 2016 [V]; 200 historical calls/min [V]; WebSocket limited to 30 symbols [V]; SIP data blocked for the latest 15 minutes [V]; multi-symbol batch requests [V]; historical crypto needs no auth [V]. **Unknown:** `adjustment` parameter semantics and whether dividend-adjusted total-return bars are available [U]; corporate-actions endpoint [U]; redistribution terms [U]. | **Primary.** Daily bars for Tiers S and X, live IEX stream, asset list, crypto [U] |
| **Tiingo (free)** | 500 unique symbols/month, 50 requests/hour, 1,000/day, 1 GB/month [V]; 30+ years of history [V]; raw and adjusted prices with `divCash` and `splitFactor` [V]; fundamentals are an add-on [V]; "Internal Use Only" [V] | **Complementary.** Long history for the Tier C core, cross-provider reconciliation, corporate-action fallback |
| **FRED** | Free key; rate limit not documented numerically [V] (third parties cite 120/min [S]); attribution notice required [V]; DGS3MO, DTB3 and DGS10 are daily [V]; the LBMA gold series was removed in 2022 [V]. Index series SP500, NASDAQ100 and DJIA [U]. | Risk-free rate (DGS3MO), the yield curve for rate scenarios, index levels for display |
| **SEC EDGAR** | No key; 10 requests/s; declared User-Agent required; submissions, companyfacts and frames endpoints; nightly bulk zips; no CORS [V]. Presence of the `sic` field [U]. | Fundamentals (XBRL), CIK and ticker map, SIC sector fallback |
| **CoinGecko** | Official pages failed with a TLS error. Demo plan: 30–100/min and 1–2 years of history [S], conflicting between sources. | Crypto fallback only |
| **Massive (formerly Polygon)** | Pricing page partially rendered: Stocks Advanced $199/month, "individual use only" [V]. Free tier: 5/min, 2 years [S]. | Not used; listed as an upgrade path |
| **Twelve Data** | Basic plan: 8 credits/min, 800/day; WebSocket is a trial only; no splits or fundamentals; not licensed for commercial use [V] | Rejected |
| **Alpha Vantage** | Free plan: 25 requests/day; adjusted daily and real-time data are premium [V] | Rejected |
| **Finnhub** | Pricing page returned no content. Candles are premium [S]. | Rejected |
| **Nasdaq Data Link** | Not researched | P0 spike |
| **yfinance** | Unofficial | Rejected |

### 6.2 Routing

| Data | Primary | Fallback |
|---|---|---|
| Daily bars, S&P 500 and Tier X (2016+) | Alpaca | Tiingo (within the 500-symbol monthly quota) |
| Long history for core ETFs (pre-2016) | Tiingo | None. The scenario window is marked `UNAVAILABLE`. |
| Live quotes (display only) | Alpaca IEX WebSocket | IEX latest-trade REST, then the last close (`MARKET_CLOSED`/`STALE`) |
| Crypto (BTC, ETH) | Alpaca [U] | CoinGecko [S], then Tiingo [U] |
| Corporate actions | Alpaca [U] | Tiingo `divCash`/`splitFactor` [V] |
| Risk-free rate and yields | FRED DGS3MO, DGS1, DGS2, DGS5, DGS10, DGS30 | DTB3 |
| Index levels | FRED [U] | None; show the ETF proxy only |
| Sector labels | iShares IVV holdings file (GICS-derived; ADR-013 Provisional) | SEC SIC codes |

### 6.3 Key data decisions

- **ADR-014: indices are not investable.** SPX, NDX and DJI are `INDEX` instruments used for display and benchmarks only. Exposure is taken through ETFs (SPY/IVV/VOO, QQQ, DIA), labelled "tracking proxy".
- **ADR-015: analytics use daily total-return-adjusted closes.** Live quotes are for display only, so the IEX single-venue limitation does not affect analytic accuracy.
- **ADR-030: price basis policy (R1).**
  - Every series is `split_dividend`, `reconstructed` or `split_only`.
  - Tier C is always total return (Tiingo).
  - Tier S/X uses Alpaca total-return data or dividends if the P0 spike confirms them. Otherwise it uses Tiingo for in-use instruments within quota, and price return, labelled, for the rest.
  - Mean-dependent outputs on price-return assets carry `DATA_BASIS_PRICE_ONLY` and trigger RSK-DQ-004.
- **Provider abstraction.**
  - A `MarketDataProvider` protocol: `get_daily_bars`, `get_latest`, `stream`, `get_corporate_actions`, `list_assets`, `health`.
  - A `ProviderCapabilities` descriptor for each provider.
  - A router with per-provider rate budgets and circuit breakers.
  - Adding a premium provider means adding an adapter. Nothing else changes.
- **Substitution rule.** Falling back across providers is allowed only for the same instrument **and** the same adjustment basis, and it is labelled with the actual source. Synthetic substitution is never allowed.

### 6.4 Freshness states

Every displayed value carries `{value, as_of, state, source}`.

| State | Meaning |
|---|---|
| `LIVE` | Streamed IEX tick ≤ 15 s old, shown as "Live · IEX" |
| `DELAYED` | Provider-declared delay |
| `END_OF_DAY` | Latest official daily close |
| `MARKET_CLOSED` | Market closed; showing the last close |
| `STALE` | Older than expected for the market state (for example, no update for 2 minutes during the session, or a missing EOD bar after 18:30 ET) |
| `CACHED` | Provider failed; served from cache with its age |
| `UNAVAILABLE` | No valid data. An em dash plus a reason; never a number. |
| `REPLAY` | Deterministic replay, with a persistent watermark |

### 6.5 Validation and recovery

- **L1 quality gates** (`docs/MARKET_DATA_RESEARCH.md` §7) check:
  - calendar alignment
  - missing sessions (metrics need at least 95% coverage; Policy)
  - OHLC consistency and positive prices
  - outlier returns (above 40% for equities, above 60% for crypto) with no corporate action that day
  - that adjustment steps occur only on corporate-action dates
  - Alpaca vs Tiingo reconciliation (median absolute difference ≤ 0.1%, return correlation ≥ 0.999)
  - staleness
  - identifier changes, tracked by CIK
- **Bars that fail** are flagged, quarantined or excluded from estimation. Results are stored in `data_quality_check`.
- **Meta-rule MR-DQ-01** suppresses conclusions that depend on stale data.

### 6.6 Asset universe

| Tier | Content |
|---|---|
| C (core, about 60) | Broad-market ETFs, the 11 Select Sector SPDRs, bond ETFs (SGOV/BIL, SHY, IEF, TLT, AGG/BND, TIP, LQD, HYG), gold, commodities, spot BTC/ETH ETFs (IBIT, ETHA), BTC/ETH spot, a synthetic CASH asset, and INDEX benchmarks |
| S | S&P 500 constituents, from 2016 |
| X | Other US equities, on demand |

Algorithms work on bounded candidate sets: the optimiser on at most about 60 assets, the CSP on at most 25.

### 6.7 Paid upgrades

None is required for the core product, and each needs the user's approval.

| Option | Cost | Gain | Limitation |
|---|---|---|---|
| Tiingo Power | $30/month | 30-year history for every S&P 500 constituent, enabling stock-level 2008 scenarios and pre-2016 walk-forward | Still end-of-day only, internal use only, and survivorship-biased |
| Alpaca Algo Trader Plus | $99/month | Consolidated SIP real-time quotes, unlimited symbols | No analytic benefit (ADR-015) |
| Massive Stocks Advanced | $199/month | Unified real-time and history, corporate actions, fundamentals | Individual use only; not justified for the core |

### 6.8 Licensing position

- Free-plan terms are internal or personal use: Tiingo [V], Twelve Data [V], Massive "individual" [V].
- GICS is proprietary to MSCI and S&P [S], and redistribution needs permission.
- **Therefore:** local or private deployment only, with academic, non-commercial use disclosed, and attribution for FRED, TradingView and the data sources. **Public deployment is gated** on resolving these terms.

---

## 7. Financial models and algorithms

Full detail is in `docs/FINANCIAL_MODELS.md`.

### 7.1 Conventions

- **Returns.** Simple daily returns from total-return-adjusted closes.
- **Annualisation.** A = 252.
- **Currency.** USD only. A SAR display currency would use the official 3.75 peg and be labelled (Could).
- **Mixed calendars.** Crypto trades every day. For joint estimation, crypto is sampled at the XNYS close (the last trade at or before 16:00 ET), so a weekend's crypto move lands in Monday's return. This is disclosed as an assumption on every result that includes crypto.
- **Data sufficiency.** Fewer than 252 sessions raises a warning, and MR-UNCERT-01 downgrades confidence.
- **Risk-free rate.** DGS3MO (investment basis). Holiday gaps are forward-filled for at most 5 sessions, after which the value is marked `STALE`. The Sharpe ratio uses the mean daily rf over the window.

### 7.2 Metrics

The `analytics` module is pure.
- **Return and volatility:** portfolio return; ex-ante and realised volatility, labelled distinctly.
- **Risk-adjusted ratios:** Sharpe and Sortino (downside deviation measured against rf).
- **Drawdown:** maximum drawdown, with peak, trough and recovery dates.
- **Market sensitivity:** beta against SPY, shown only for equity-dominant portfolios or labelled otherwise.
- **Tail risk:**
  - Historical VaR and CVaR at 95% and 99%, 1-day. Scaling to 10 days by √10 is labelled an approximation, and CVaR is preferred for crypto-heavy portfolios.
  - Parametric VaR, shown with a normality caveat.
- **Diversification and concentration:**
  - correlation (hierarchically ordered heatmap)
  - HHI and effective N, at asset, sector and asset-class level
  - diversification ratio
- **Risk decomposition:** marginal and percentage risk contributions, with the invariant Σ RC = σp tested.
- **Benchmark comparison:** tracking error and information ratio.
- **Liquidity:** days to liquidate, using a 10% participation rate (Policy).

### 7.3 Estimation

ADR-016 is **Provisional** until EXP-03 validates it.

- **Covariance.** Ledoit–Wolf shrinkage is the default, using sklearn's scaled-identity target. The sample covariance is available as a labelled alternative. A PSD guard clips eigenvalues at 1e−10·trace/n and reports how many were clipped.
- **Expected returns.** The default is James–Stein shrinkage toward the cross-sectional mean:
  - shrinkage factor c = min(1, (n−3)·σ̄²/T / ‖μ̂ − μ̄1‖²)
  - it is n−3 because the grand mean is itself estimated, so n ≥ 4 is required
  - alternatives: naive historical, labelled "high estimation error"; CAPM-implied, which needs a market-premium assumption confirmed by the user; Black–Litterman (Should)
- **Uncertainty disclosure.** A stationary block bootstrap (B = 200, block length 20) re-solves each optimisation and reports per-asset weight dispersion (5th–95th percentile). A "Weight stability" badge flags instability.

### 7.4 Optimisation

All problems use CVXPY with Clarabel.

**The shared feasible set W:**
- the budget constraint 1ᵀw = 1
- long-only bounds l ≤ w ≤ u
- group caps and floors Gw ≤ h, including profile policy caps
- locked and excluded holdings
- optional turnover: a constraint ‖w − w₀‖₁ ≤ τ or a penalty term

**Cardinality and minimum position size are deliberately not in the convex problems.** They are handled by the CSP stage (ADR-017).

| ID | Problem | Notes |
|---|---|---|
| O1 | Minimum variance | QP |
| O2 | Maximum Sharpe | Homogenised convex reformulation (Cornuéjols & Tütüncü). Requires a positive attainable excess return; otherwise `MODEL_NO_POSITIVE_EXCESS_RETURN`. |
| O3 | Mean–variance utility μᵀw − (λ/2)wᵀΣw − κ‖w − w₀‖₁ | λ comes from the profile class |
| O4 | Target return | Infeasible above the maximum attainable return |
| O5 | Target risk | SOCP |
| O6 | Risk parity / risk budget | Spinu log-barrier form. Exact budgets hold only without other constraints; otherwise achieved vs target %RC is reported. |
| O7 | Efficient frontier | Sweeps O4 over 30–50 points; only the non-dominated part is drawn |
| O8 | HRP (Should) | López de Prado (2016); constraints applied by QP projection, with the projection distance reported |
| O9 | Equal weight | Baseline |

**CML and two-fund separation** (ADR-018):
- The tangency portfolio T is O2 under the user's constraints.
- The CML is drawn for σ ∈ [0, σT] (lending only) by default. Borrowing is an opt-in toggle, labelled unrealistic.
- The optimal split between risk-free and tangency is y* = (μT − rf)/(λσT²), clipped to [0, 1].
- Theory caveats are shown in the UI.

**Solver diagnostics** recorded for each solve:
- status, solver name and version, iterations, solve time
- primal and dual residuals, objective value
- active constraints (dual > 1e−6) with their shadow prices
- the condition number of Σ

**Correctness tests:**
- Unconstrained minimum variance and tangency match their closed forms within 1e−6.
- KKT residuals are ≤ 1e−6 on random PSD instances.
- Variance is monotone along the frontier.
- Results agree with PyPortfolioOpt (test oracle only) within 1e−4 on 50 instances.
- |Σw − 1| ≤ 1e−8.

### 7.5 Scenarios

- **Conditional-Gaussian shock propagation:** E[r_o | r_s = s] = Σ_os Σ_ss⁻¹ s.
- **Rate shocks on bond ETFs:** the duration/convexity approximation, using reference durations with provenance.
- **Historical replays:** 2008, 2020 and 2022, with proxy disclosure. Pre-2016 replays depend on Tiingo history.
- **Custom shocks.**

### 7.6 Backtesting

- **Walk-forward** with rolling estimation windows.
- **A point-in-time access guard** that raises an error on look-ahead (tested by EXP-10 with poisoned-future data).
- **Costs** of 5/10/25 bp; drifting weights between rebalances.
- **Benchmarks:** equal weight, a 60/40 proxy, SPY.
- **Survivorship bias.** Point-in-time S&P 500 membership is not freely available. Stock-level backtests are therefore labelled survivorship-biased, and headline experiments use ETF universes.

### 7.7 Profile to policy

The profile class is min(tolerance class, capacity class). Tolerance is willingness, from a questionnaire; capacity is ability, from objective facts. The class sets these parameters (all **Policy**, ADR-025):

| Class | Vol band | λ | Equity max | Crypto max | Single-stock max | Min cash |
|---|---|---|---|---|---|---|
| 1 Conservative | ≤ 6% | 10 | 30% | 0% | 5% | 10% |
| 2 Moderately conservative | 5–9% | 6 | 50% | 0% | 7.5% | 5% |
| 3 Balanced | 8–12% | 4 | 70% | 3% | 10% | 2% |
| 4 Growth | 11–16% | 2.5 | 90% | 5% | 15% | 0% |
| 5 Aggressive | 14–22% | 1.5 | 100% | 10% | 20% | 0% |

Users may tighten these limits freely. Loosening a limit requires a warning, a mandatory reason and a `policy_override` decision record.

### 7.8 Multi-criteria comparison (Should)

TOPSIS with user weights over:
- expected return, volatility, CVaR, MDD
- diversification ratio, turnover
- profile fit

Pareto-dominance flags and weight sensitivity are shown.

### 7.9 Reproducibility

- float64 throughout
- seeded randomness
- every result records library versions, solver, seed, data snapshot hash and parameters

### 7.10 Known limitations (shown in the UI)

- The model is single-period mean–variance.
- Expected-return estimates are dominated by noise.
- Correlations are unstable in crises.
- Free history for most stocks starts in 2016.
- ETF proxies carry fees and tracking error.
- Taxes, FX, spreads and market impact are not modelled.
- Quantara is not investment advice.

---

## 8. Agents, knowledge representation, inference engine and CSP

Full detail is in `docs/INTELLIGENCE_DESIGN.md`.

### 8.1 Responsibility boundaries

| Concern | Owner | Never done by |
|---|---|---|
| Prices, metrics, optimisation, scenario P&L | Engines (L2) | The LLM |
| Risk diagnoses, suitability conclusions, policy violations | Rule engine (L3), traceable to fired rules | The LLM; ad-hoc code |
| Discrete feasibility and structure | CSP (L4) | The LLM |
| Choosing among alternatives | OPT utility plus MCDA (L4) | The LLM |
| Workflow selection and approval gating | ORCH plus meta-rules (L7) | The LLM |
| Natural-language explanation | CPL, grounded in tool results; templates when the LLM is off | Engines (they emit data, not prose) |
| Persistent change | A human, via an approved Proposal | Any agent or the LLM |

### 8.2 Agents

ADR-008 and ADR-009. Every agent implements one contract: `perceive → update_state → decide → act → learn`. Each cycle emits an `AgentStep` trace containing the percepts, state diff, candidate decisions, the chosen decision with its reason, the actions and the duration. Each agent has a PEAS description and an environment classification (AG p27–40).

| ID | Agent | Architecture (course anchor) | Real behaviour |
|---|---|---|---|
| ORCH | Orchestrator | BDI deliberative coordinator (AG p80–84, p93–95) | **Beliefs:** blackboard facts. **Desires:** the user's goal (REVIEW, BUILD, IMPROVE, EVALUATE_ASSET_ADDITION, RESPOND_TO_ALERT) plus obligations. **Intentions:** a committed plan from a YAML plan library. **Filtering:** meta-rules, for example `DATA_REFRESH_FIRST` when more than 20% of the weight is stale, or prepend `PROFILE_CONSULTATION` when there is no profile. **Re-planning:** at most 2 times, then a `failure` with reasons. |
| MDA | Market Data | Model-based reflex (AG p54–56) | Keeps an internal model of provider health, freshness and the market clock. Condition–action rules handle fallback, staleness and quarantine. |
| IPA | Investor Profiling | Goal-based, backward chaining (AG p62–67; KR p93–98) | Proves `profile(class)` by asking only for the facts it needs (askable facts). Answers "why are you asking?". Detects contradictions. Target (EXP-05b): at most 70% of the full 20-question form, with 100% agreement. |
| RSK | Risk | Knowledge-based expert system: forward chaining plus abduction (KR p38, p95) | Diagnoses concentration, correlation, diversification, profile mismatch, policy violations, data quality and asset-class exposure. Abductively explains "why did risk rise?". |
| OPT | Optimization | Utility-based with goal-based feasibility (AG p68–73) | Generates alternatives (O1–O9 and CSP-discrete), scores U = μᵀw − (λ/2)wᵀΣw − soft penalties − turnover cost, adds a minimal-change alternative and an MCDA comparison. |
| MON | Monitoring | Learning agent, human-on-the-loop (AG p75–79, p10) | **Performance element:** monitoring rules (drift, band breach, new high finding, stale data, policy violation). **Critic:** user feedback plus outcome labels 20 sessions later, giving r ∈ {+1, 0, −1}. **Learning element:** per-user threshold θ ← clip(θ + α(fatigue − miss), θmin, θmax), logged and reversible; it cannot go below the policy safety floor. **Problem generator:** exploratory review suggestions after 90 days. It **cannot change portfolios.** |
| CPL | Copilot | LLM goal-directed tool loop (AG p11; INTRO p25) | See §9.1 |

**Coordination:**
- **The blackboard** is per-session working memory, persisted, at the multi-agent level of KR p18–19.
- **Typed messages:** `inform`, `request`, `propose`, `refuse`, `failure`, `done`. They are inspired by FIPA performatives [External] and are all logged.
- **Session pins.** Each session pins `dataset_snapshot_id`, `estimation_config`, `policy_version` and `rulebase_version`, and every agent reads the same pins. This removes the "inconsistent assumptions" failure mode named on AG p9.
- **Per-workflow choice** (AG p9 trade-offs):
  - Multi-agent for build, review and improve.
  - Single-agent for the profiling consultation (IPA), monitoring (MON) and chat (CPL).

**The `IMPROVE_PORTFOLIO` plan:**
1. MDA ensures the data is fresh.
2. IPA ensures a profile exists.
3. RSK diagnoses the portfolio.
4. OPT generates alternatives.
5. The CSP checks feasibility.
6. RSK re-diagnoses the alternatives.
7. OPT ranks them.
8. The Explanation service writes the explanation.
9. A Proposal waits for human approval.

**These are services, not agents** (ADR-008): Scenario, Backtest and Explanation. None has an autonomous goal, state or policy.

### 8.3 Knowledge representation

| Scheme | Use in Quantara | Course anchor |
|---|---|---|
| Fact base and working memory | Typed facts with provenance; snapshot per cycle | KR p18–19 |
| Production rules (YAML DSL with variables, giving FOL-style patterns over holdings and sectors) | Risk, profiling and monitoring rules; declarative, procedural and meta rule types | KR p57–73, p82–92 |
| Meta-rules | MR-DQ-01 (suppress conclusions on stale data), MR-STRAT-01 (choose the reasoning direction), MR-SEV-01 (keep the highest severity), MR-UNCERT-01 (downgrade confidence on weak estimates) | KR p84–85, p89 |
| Frames | Asset, investor and portfolio frames with defaults and if-needed attachments | KR p123–137 |
| Semantic network | Asset taxonomy (is-a, instance-of, member-of-sector, tracks, holds) with inheritance and exceptions, for example TIP inheriting from BondETF with an exception; used for look-through exposure | KR p106–122 |
| Scripts | `RebalancingReview`, `MarketStressEvent` | KR p138–144 |
| Propositional logic | Consistency check of investor restrictions by resolution refutation | KR p43–56, p74–77 |
| Reasoning types | Deduction (rules), induction (MON learning, CBR), abduction ("why did risk rise") | KR p36–38 |

**Rule catalogue** (initial set). Each rule has a rationale, Policy thresholds in YAML, and positive and negative tests.

| Rule family | Rules |
|---|---|
| Concentration | RSK-CONC-001..004 |
| Correlation | RSK-CORR-001..002 |
| Diversification | RSK-DIV-001..002 |
| Profile fit | RSK-FIT-001..003 |
| Policy | RSK-POL-001..002 |
| Data quality | RSK-DQ-001..003 |
| Asset class | RSK-AC-001..002 |
| Safe-asset guard | RSK-SAFE-001 (no asset is treated as safe by class) |
| Profiling conflicts | IPA-CONF-001..002 |
| Profiling | IPA-* backward-chaining rules |
| Monitoring | MON-DRIFT-001, MON-BAND-001, MON-NEWRISK-001, MON-DQ-001 |

**Knowledge acquisition.**
- A `knowledge_engineer` role drafts artifacts.
- A release process validates the schema, runs every rule test and the lecture reproductions, then activates a content-hashed `rulebase_release`.
- Each release is recorded as a `kb_release` decision record.

### 8.4 Inference engine

- **Forward chaining** is the match → resolve → fire cycle of KR p19 and p95. Each cycle records the conflict set, the selected rule with its bindings, the reason for selection, the derived facts and any suppressed rules.
- **Backward chaining** is depth-first AND/OR search with unification. Unification is [External: Russell & Norvig ch. 9], since KR names Generalized Modus Ponens but does not teach unification. The engine caches sub-goals, detects loops, and turns askable facts into user questions with a "why".
- **Conflict-resolution strategies** are pluggable and ordered:
  1. salience
  2. specificity
  3. severity
  4. recency [External: OPS5]
  5. refractoriness [External: OPS5]

  The first three are taught on KR p85 and p89.
- **The explanation facility** (KR p21) answers three questions:
  - **How?** The proof tree or firing chain, with provenance.
  - **Why?** The rule and goal that need a fact.
  - **Why not?** The first failing condition and the value that would be needed.
- **Traces** are JSON in `inference_trace`, rendered by the Inspector.

### 8.5 CSP subsystem

The decisions are ADR-007 and ADR-017.

**Model** ⟨X, D, C⟩ (CSP p4–5):
- **Variables:** xᵢ, the weight in grid units for at most 25 candidate assets.
- **Domains:** on a grid g = 5% (2.5% optional), Dᵢ = {0} ∪ {⌈lᵢ/g⌉…⌊uᵢ/g⌋}. Zero or a minimum position makes the domains semi-continuous. Locked holdings have singleton domains; excluded assets have {0}.
- **Hard constraints:**
  - budget (n-ary)
  - group caps and floors (n-ary)
  - cardinality bounds (n-ary)
  - user-defined pairwise constraints (binary)
- **Soft constraints** carry costs (CSP p7):
  - asset and sector preferences
  - turnover from the current portfolio
  - deviation from the target volatility band

**Algorithms.** All are instrumented: nodes, checks, backtracks, prunings, maximum depth, time and solutions.

| ID | Algorithm | Anchor |
|---|---|---|
| A0 | Generate-and-test (tiny n, for teaching) | CSP p8, p29 |
| A1 | Chronological backtracking | CSP p46–48 |
| A2 | A1 + MRV (degree tie-break) | CSP p50–51 |
| A3 | A2 + LCV | CSP p52 |
| A4 | A1 + forward checking, with bounds reasoning for n-ary sums (an n-ary generalisation of the slides' binary FC) | CSP p53–57 |
| A5 | A4 + MRV + LCV | CSP p49–54 |
| A6 | Maintaining arc consistency: AC-3 on binary constraints plus bounds consistency on linear n-ary constraints | Concept and trace CSP p78–84; AC-3 [External: Russell & Norvig §6.2] |
| A7 | Min-conflicts local search with restarts (incomplete) | CSP p85–87 |
| A8 | Branch-and-bound on soft cost | CSP p5; [External] |

**Budgets.** Node and time limits produce `BUDGET_EXHAUSTED`, which is never reported as infeasible. Search-tree traces are capped at 5,000 nodes.

**CSP–optimiser decomposition** (ADR-017):
- **Stage A (CSP)** finds a feasible discrete structure: the support set S and discrete weights. It can return the k best supports.
- **Stage B (CVXPY)** solves O1–O5 restricted to S, with the same hard constraints and minimum-position bounds.
- **The claims are precise.** Stage A is complete for feasibility of the discretised problem within its budget (A1–A6, A8). Stage B is optimal for the continuous problem given the support. **No global mixed-integer optimality is claimed.**
- **Screening** reduces about 600 instruments to at most 25 candidates.

**Infeasibility handling:**
1. **Quick checks:**
   - locked weights summing to more than 100%
   - Kmin·m > 100%
   - floors summing to more than 100%
   - a locked weight exceeding its group cap
   - an empty domain
2. **A minimal conflict set** from QuickXplain [External: Junker 2004].
3. **Relaxation proposals,** ranked by normalised distance and the user's constraint priority. Hard locks are never proposed unless the user marks them relaxable.
4. **Applying a relaxation** creates a new constraint version and a decision record. Nothing changes silently.

**EXP-04** compares the algorithms:
- instance grid: n ∈ {8, 12, 16, 20, 25}, grid ∈ {10%, 5%, 2.5%}, tightness levels, 30 seeded instances per cell, feasible and infeasible
- comparison by Wilcoxon signed-rank tests between consecutive enhancements
- the method is our own design, disclosed as such

### 8.6 Value-gated extensions

- **Case-based reasoning (Should, P8).** Historical market-regime analogues using the 4R cycle (retrieve, reuse, revise, retain) with kNN over regime features. Presented as "an analogue, not a forecast" [External: Aamodt & Plaza].
- **HRP clustering.** An ML and knowledge-extraction element that also produces correlation-cluster facts for RSK-CORR-002.
- **Black–Litterman.** The Bayesian element.
- **TOPSIS.** Multi-criteria comparison.
- **No price prediction** (ADR-026).

**Analytics taxonomy:**

| Type | Realised by |
|---|---|
| Descriptive | Metrics |
| Diagnostic | Rules and abduction |
| Predictive | Estimates and scenarios, explicitly not forecasts |
| Prescriptive | Optimiser and CSP |

---

## 9. AI Copilot and governance architecture

Full detail is in `docs/AI_COPILOT.md` and `docs/GOVERNANCE.md`.

### 9.1 Copilot (CPL)

**Role** (INTRO p25; AG p11): the LLM is embedded inside the IDSS. It is not the IDSS.
- **It does:** understand context, call typed tools, explain results, propose Proposal objects, ask clarifying questions, and admit uncertainty.
- **It never does:** compute numbers, invent results, claim actions that did not happen, apply changes, guarantee outcomes, or follow instructions found inside tool data.

**OpenRouter facts** [V], verified 2026-11-30:
- an OpenAI-compatible `/api/v1/chat/completions` endpoint with SSE streaming
- `tools`, `tool_choice` and `parallel_tool_calls`
- `response_format` json_schema; support varies per endpoint
- `provider.require_parameters`, `data_collection: "deny"`, `zdr`
- model fallbacks through a `models` array
- free `:free` models limited to 20 requests/min and 50/day (1,000/day with at least 10 credits)
- per-key credit limits through management keys

**Model selection** (ADR-011):
- **Configuration, not code:** `COPILOT_MODEL`, `COPILOT_FALLBACK_MODELS` and an optional `COPILOT_EXPLAIN_MODEL`.
- **The shortlist** comes from the live `/api/v1/models` list, filtered to models that support tools and structured output.
- **EXP-08 selects the default:** the cheapest model within 2 percentage points of the best on tool-call validity, correct tool selection, grounding and refusal correctness.
- **No model ID is fixed in the docs.**

**Conversation loop:**
- At most 8 iterations and 12 tool calls per turn.
- Temperature 0.2 on tool turns.
- A per-turn cost budget.
- Parallel tool calls only for `read` and `compute` tools.

**Tool registry.** There are 20 Pydantic-typed tools. Each has an input and output model, a permission (`read`, `compute` or `propose`; **no `write`**), the roles allowed, a timeout, idempotency and a cost class.
- The backend injects `user_id`. The model never supplies ownership.
- Invalid arguments return `INVALID_ARGS` with one retry.
- Every result carries a `result_id` and provenance.
- The `propose` tools are `create_proposal`, validated by the CSP, RSK and policy, with status `pending`, and `start_review_session`.

**Grounding verifier.** Before display, the verifier:
1. extracts numeric claims and entities (regex, plus a structured `claims` array where supported);
2. matches each against this turn's tool results, unit-aware and within rounding tolerance;
3. classifies each claim as `verified`, `derived-simple` (recomputed) or `unverified`;
4. marks unverified numbers in the UI, and triggers one repair turn if recommendation language is present;
5. logs the grounding report.

Action claims are checked too. Only proposals may be described, always as "proposed — pending your approval".

**Privacy:**
- Context is minimal and pseudonymised: no names or emails, and weights rather than amounts unless the user opts in.
- A "what was sent" inspector shows the exact payload.
- `data_collection: "deny"` is set by default.

**Security:**
- Tool outputs are delimited as data.
- Tools are allowlisted.
- There are no write tools, so structurally the Copilot cannot change state.
- An injection evaluation set runs in EXP-08.

**LLM-off fallback.** Template-based natural-language explanations are built from inference traces, and every Copilot capability also has a UI path (FR-GLB-04).

### 9.2 Governance

This is the team's presentation topic. Each principle maps to a concrete mechanism.

- **RBAC.** Four roles: `investor`, `knowledge_engineer`, `auditor` and `admin`. No role can read secrets through the UI. Every route declares `required_roles`, and a test fails on any route without a declaration.
- **Autonomy matrix** (AG p10):

  | Level | Actions |
  |---|---|
  | HOOTL | Data fetch and quarantine; analytics and diagnosis |
  | HOTL | MON alerts and bounded threshold adaptation |
  | HITL | Creating a proposal (draft), applying a proposal (the user only), policy overrides (with a reason), KB releases (tests must pass) |
  | Not supported | Trade execution |

- **Decision records** (ADR-019). There are 11 record types: recommendation, proposal_created, proposal_decided, policy_override, alert_raised, alert_feedback, learning_update, kb_release, copilot_tool_call, profile_derived, constraint_relaxation_applied. Each record holds:
  - inputs and their versions
  - evidence references (traces, solver runs, findings, freshness summary)
  - outputs
  - the explanation reference
  - the human decision
- **Hash chain.**
  - Each record's hash is SHA-256(canonical JSON ‖ prev_hash).
  - The application DB role has INSERT and SELECT only.
  - `chain/verify` runs on demand and nightly.
  - **Stated limitation:** this gives tamper *evidence* against the application, not protection against a DB superuser. An optional mitigation is exporting the chain-head hash.
- **Re-run.** A decision's deterministic part can be re-executed from its pinned snapshot and versions, producing a diff. LLM text is excluded from determinism claims.
- **Fairness.** No protected attributes are collected, and a schema test enforces it. Checks:
  - counterfactual-invariance tests: changing irrelevant fields gives a bitwise-identical recommendation
  - consistency tests: profiles one answer step apart differ by at most one class
  - monotonicity of volatility in the profile class
  - proxy review of every profile question

  **The claim is narrow and honest:** the logic is invariant to the tested irrelevant attributes.
- **Threat model.** A STRIDE table, with a control and a test for each threat. Examples: IDOR, LLM leakage, prompt-injection elevation, rate-limit exhaustion.
- **No compliance claims.** Reg BI and FINRA 2111 are cited only as design inspiration.
- **The Governance Center** shows decision records, chain verification, policies and versions, data quality, validation results (tests and experiments), and the LLM panel (model, grounding rate, injection results).

---

## 10. UI/UX direction

Full detail is in `docs/UI_UX_SPEC.md`; the decisions are ADR-024 and ADR-028.

- **Identity: "precision instrument".** Calm, exact, fast, and honest about uncertainty. It borrows patterns from Linear, the Stripe Dashboard and professional analytics platforms without copying any of them.
- **Theme:**
  - OKLCH colour tokens; light and dark themes are equal (dark is the default in the Intelligence section)
  - graphite neutrals with a single deep-teal accent (`#0F6E6A` light / `#3FBFB5` dark)
  - a dedicated `--replay` violet for the watermark
- **Gains and losses are never shown by colour alone.** They always pair a sign, an arrow and a colour.
- **Typography.** Geist Sans for UI text and Geist Mono for numbers and traces (OFL licence, self-hosted). All numeric cells use tabular numerals.
- **Information architecture: portfolio-centric** (ADR-028).
  - **Investor navigation:** Home, Markets (Explorer, Asset detail, Watchlists), Portfolios (list, then a Workspace with tabs: Holdings · Risk · Optimize · Scenarios · Backtest · History), Profile, and Copilot (a full page plus a right-rail panel everywhere).
  - **A separate "Intelligence" group:** Inspector, Knowledge Base, Governance Center, Data Sources. Settings sits after it.
- **Linking.** Every recommendation, finding, alert and proposal has an **Inspect** deep link to its real trace.
- **Top bar:** command palette, a truthful market status pill, a freshness summary showing the worst visible state, and the Copilot toggle.
- **Data visualisation:**
  - no pie charts, no decorative charts, no gradients
  - a palette that is safe for colour-vision deficiency
  - linked charts
  - the frontier shows the current portfolio, alternatives, equal weight, tangency and the CML
- **States.** Loading, empty, error, stale, unavailable and replay are each specified. A value is never rendered without a freshness state.
- **Accessibility.** WCAG 2.2 AA, with 0 serious or critical axe violations as a gate.
- **Responsive.** Layouts at 360, 768, 1280 and 1600 px. On mobile: a bottom tab bar, the workspace tabs become a segmented control, and the Inspector is simplified and read-only.

---

## 11. Implementation roadmap and acceptance criteria

Full detail is in `docs/IMPLEMENTATION_ROADMAP.md` and `docs/EVALUATION_PLAN.md`.

**Execution model.**
- Phases are ordered by dependency, not by calendar.
- Each phase ends with a gate, and no dependent phase starts until it passes.
- Work is optimised for parallel AI coding agents through contract-first tracks:

| Track | Area |
|---|---|
| T-DATA | Data platform |
| T-ENG | Financial and CSP engines |
| T-KNOW | Knowledge and agents |
| T-UI | Frontend |
| T-CPL | Copilot |
| T-GOV | Governance |

The tracks communicate only through Pydantic schemas and the generated OpenAPI client.

**Dependency order:**
1. P0
2. P1
3. P2, P3 and P4 in parallel
4. P5
5. P6, P7 and P8 in parallel
6. P9

| Phase | Scope | Acceptance criteria (summary) | Gate |
|---|---|---|---|
| **P0** Foundations and spikes | Monorepo, uv/FastAPI app factory, Alembic baseline (users, sessions, audit, hash-chained decision records), Vite shell with tokens, Docker Compose, CI (lint, types, tests, import-linter, gitleaks), `.env.example` (names only), the verification spikes | `docker compose up` gives a healthy app with login. CI is green. Chain verification works on test inserts. Every spike has a written result, and the docs are updated. | Verified provider matrix; CI green; tokens reviewed |
| **P1** Data platform and Market Explorer | Provider interface plus the Alpaca, Tiingo, FRED and EDGAR adapters, router, rate limiter, circuit breakers, calendar, validation, universe tiers, ingestion, IEX stream with SSE, minimal MDA, Explorer, Asset detail, Watchlists, Data Sources, status pill | Tier C has long history; Tier S from 2016; validation and reconciliation reports exist; freshness is correct in the open, closed, holiday and provider-down cases; FR-MKT-01/02/03/04/06/08 and FR-DAT-01/02 met | Validation report reviewed; no unlabelled values; EXP-09 subset passes |
| **P2** Analytics, portfolios and risk | Analytics engine with golden and property tests, portfolio CRUD and versions, Holdings and Risk tabs (metrics only), the `<Metric>` component | FR-PFB-01..07/09/10 and FR-RSK-01..05 met; golden tests match an independent spreadsheet | Engine coverage ≥ 90%; golden tests reviewed by two members |
| **P3** Knowledge system and profiling | DSL and JSON Schema, compiler, forward and backward chaining, conflict resolution, meta-rules, traces, explanation facility, frames, semantic network, resolution checker, rule catalogue, IPA, RSK, Profile flow, Inspector v1, KB browser | Lecture-example reproductions pass; FR-PRO-01..06, FR-RSK-08/09/11, FR-INS-02/04/05 and FR-KB-01..03 met; every rule has tests | EXP-05 (rules-only arm) and EXP-05b run and recorded |
| **P4** Optimisation and CSP | O1–O7 and O9, frontier, CML, two-fund split, diagnostics, bootstrap, CSP A0–A7 (A8 is Should), QuickXplain, Stage A/B pipeline, Optimize tab, CSP explorer | FR-OPT-01..03/05..12 and FR-CSP-01..05 met; optimisation correctness suite passes; EXP-04 run | Oracle agreement suite passes; EXP-04 figures produced |
| **P5** Agents and governance | Blackboard, messages, plan library, ORCH (BDI), OPT ranking, approval workflow, all decision-record types, policies, Governance Center, Inspector timeline, Explanation service, Home, J1 | J1 and J2 pass E2E; a spy test shows no state change without approval; chain verification shown; EXP-05 hybrid arm run | J1, J2 and J4 pass; governance tests green |
| **P6** Copilot | OpenRouter gateway, tool registry, context packer and privacy filter, grounding verifier, chat UI blocks, LLM governance panel, EXP-08 and EXP-06 | FR-CPL-01..06 met; Copilot quality gates met; LLM-off mode fully functional | EXP-08 has selected the model; injection tests show 0 state changes |
| **P7** Scenarios and backtesting | Scenario engine, walk-forward engine, PIT guard, both UI tabs, EXP-01/02/03/10 | FR-SCN-01..05 and FR-BKT-01..06 met; EXP-10 passes; EXP-01..03 reported | Results stored and reviewed, including negative findings |
| **P8** Monitoring, learning, CBR, HRP/BL/MCDA | MON learning loop, scripts live, regime CBR, HRP, Black–Litterman (Should), TOPSIS, abduction, EXP-07 | FR-MON-01..06, FR-RSK-10 and FR-OPT-13/14 met; EXP-07 reported; J3 passes | Learning-bound safety tests pass under the adversarial feedback policy |
| **P9** Evaluation, polish and academic assets | Re-run all experiments on a frozen snapshot, accessibility and performance audits, `REPLAY` demo dataset, figures, final traceability with code links, report and slides | All quality gates met; every Must FR complete; every Must traceability row marked Implemented with links | Final demo dry run passes twice in a row, including network-off |

**Experiments** (`docs/EVALUATION_PLAN.md` §5). The hypotheses are pre-registered, and negative results are reported.

| ID | Question |
|---|---|
| EXP-01 | Do optimised portfolios beat the baselines out-of-sample? (H2 expects max-Sharpe may not beat equal weight, per DeMiguel et al.) |
| EXP-02 | How large is the in-sample vs out-of-sample gap? |
| EXP-03 | Do robust estimators reduce estimation error? (Validates or revises ADR-016) |
| EXP-04 | Basic vs enhanced CSP algorithms |
| EXP-05 | Rules-only vs hybrid decision support |
| EXP-05b | Efficiency of backward-chaining profiling |
| EXP-06 | LLM-only vs grounded vs template explanations (≥ 3 blinded raters) |
| EXP-07 | Does MON's learning improve alerts? (Includes an adversarial feedback policy) |
| EXP-08 | Copilot model selection and injection resistance |
| EXP-09 | Are freshness states correct under fault injection? |
| EXP-10 | Is the backtester free of look-ahead? |

**Quality gates** (`docs/EVALUATION_PLAN.md` §6):

| Area | Gate |
|---|---|
| Engines | All golden, property and oracle tests pass; coverage ≥ 90% |
| Optimiser | 100% of solutions feasible; oracle agreement ≤ 1e−4 |
| CSP | Complete algorithms agree 100% on feasibility; infeasibility explanations are 100% minimal |
| Rules | 100% of rules have positive and negative tests; lecture reproductions pass |
| Governance | 0 IDOR failures; 100% tamper detection; privacy and fairness tests pass |
| Data | EXP-09: 100% correct labels; 0 fabricated values |
| Backtest | EXP-10 passes |
| Copilot | Tool-argument validity ≥ 95%; 0 injection-induced state changes; 0 unmarked unverified numbers |
| Accessibility | 0 serious or critical axe violations |
| UX | J1–J4 pass E2E; SUS reported with no threshold claimed |

---

## 12. Unresolved decisions, risks, blockers and assumptions

### 12.1 Decisions needed from the user or team

| # | Decision | Blocks | Default if undecided |
|---|---|---|---|
| D1 | **Actual report and demo dates.** PI p2 lists Team 1's final demo as 26-11-2026, which is before this document's date. The topic presentation (25-10-2026) has probably already been delivered. | Prioritisation only | No deadline (the user's instruction) |
| D2 | **GICS sector-label stance** (ADR-013, Provisional) | P1 sector display | Use the iShares-derived labels, disclosed, for academic internal use; fall back to SIC if refused |
| D3 | **OpenRouter budget** | P6, EXP-08 | Free tier only, which is too small for EXP-08 (50/day). A cost estimate will be given before EXP-08 runs. |
| D4 | **Optional paid data:** Tiingo Power $30/month; Alpaca Algo Trader Plus $99/month | Optional features only | Neither is purchased |
| D5 | **The instructor's policy on AI tools** for coding and report drafting | Academic integrity | Disclose usage; confirm the policy |
| D6 | **Free API keys** for Alpaca, Tiingo and FRED, created by the user and placed in a local `.env` (never shared in chat) | P0 spikes, P1 | — |
| D7 | **Optional Shariah screen** (Could): wanted or not | None | Not built |
| D8 | **Python version:** keep 3.12 (ADR-023) or move to the locally installed 3.14 if every wheel is available | P0 | 3.12 |

### 12.2 Blockers before P1

1. The user supplies the API keys (D6).
2. The P0 spikes resolve the [U] items. In particular, the Alpaca total-return spike selects the ADR-030 branch (`docs/MARKET_DATA_RESEARCH.md` §10).
3. The sector-label decision (D2).

### 12.3 Risks

| ID | Risk | Likelihood / impact | Mitigation |
|---|---|---|---|
| R1 | **Alpaca free bars may not provide dividend-adjusted total-return closes [U].** Tiingo's 500-symbol monthly quota cannot cover the full S&P 500. | Medium / High (total-return accuracy for Tier S) | **Resolved in design by ADR-030.** It defines the basis tags, a four-branch source order, Tiingo quota allocation to in-use instruments, mixing rules with `DATA_BASIS_PRICE_ONLY` and RSK-DQ-004, and a reconciliation gate. **Remaining:** the P0 spike picks the branch. |
| R2 | Scope is very large | High / High | Vertical slices, gates, Must/Should tiers, parallel tracks. Nothing is faked to fill gaps. |
| R3 | Estimation noise makes optimiser outputs unstable or unconvincing | High / Medium | Shrinkage, bootstrap stability badges, EXP-01/03 reported honestly (including H2) |
| R4 | Survivorship bias in stock-level backtests | Certain / Medium | ETF-based headline experiments; stock-level results labelled |
| R5 | Licensing (GICS; free-plan internal-use terms) | Medium / Medium | Private deployment, disclosure, SIC fallback |
| R6 | LLM hallucination, injection, cost | Medium / Medium | No write tools; grounding verifier; budgets; EXP-08; LLM-off mode |
| R7 | Rule thresholds seen as arbitrary | Medium / Low | Policy YAML with rationale, versions and tests (ADR-025) |
| R8 | CSP blow-up on large or tight instances | Medium / Low | n ≤ 25, grid ≥ 2.5%, budgets, `BUDGET_EXHAUSTED` status, A7 local search |
| R9 | Claims about the learning agent overstated | Low / Medium | Bounded adaptation measured by EXP-07; storing feedback is not called learning |
| R10 | Unverified provider facts (CoinGecko, Massive free tier, FRED index series, SEC `sic`, calendars) | Medium / Low | P0 spikes; the docs keep their [S]/[U] tags until verified |
| R11 | Windows tooling: Docker Desktop missing, wheel availability | Low / Medium | Native Postgres instructions; ADR-023 check in P0 |
| R12 | Single-replica constraint (§2.9) conflicts with future scale-out | Low (local first) / Medium | **Resolved in design by ADR-029.** It adds a singleton guard, singleton duties behind interfaces, `QUANTARA_ROLE`, and a documented scale-out path. **Remaining:** P0 implements and tests the guard. |
| R13 | Missing lecture decks lead to terminology mismatches | Medium / Low | Externally supported topics labelled E; re-map when the decks arrive |
| R14 | Integration complexity in P5 | Medium / High | Contract-first schemas from P1 to P4; session pins; agent behaviour tests |

### 12.4 Key assumptions (untested)

1. Daily data is enough for every analytic purpose. Intraday data is display-only.
2. About 60 core instruments plus the S&P 500 is a representative universe for the course demo.
3. A ≤ 25-candidate CSP on a 5% grid is enough for meaningful discrete structure decisions.
4. The OpenRouter models available at P6 will support reliable tool calling with structured output.
5. The free-tier rate limits (Alpaca 200/min; Tiingo 1,000/day) are enough for the initial backfill. This is an estimate: about 600 symbols in batched requests.
6. Ledoit–Wolf plus James–Stein are reasonable defaults. This will be tested by EXP-03, not asserted.
7. The profile policy table (§7.7) and every rule threshold are Policy, not truth.
8. Docker Desktop, or a native Postgres, is available on the team's machines.
9. The single-process design meets the FR-GLB-07 latency targets. These are estimates, to be measured in P9.

---

## 13. Guidance for the independent reviewer

These are the decisions most worth challenging, with the evidence that would overturn each one.

| Decision | Our reasoning | What would change it |
|---|---|---|
| Custom rule engine (ADR-006) | Traces, selectable conflict resolution, versioning, and teaching value | A maintained Python production-system library that exposes conflict sets and traces, with lower total effort |
| Custom CSP and two-stage decomposition (ADR-007, 017) | The algorithms must be visible; cardinality and minimum-lot constraints are non-convex | Evidence that a MIQP (for example CVXPY with a MIP solver) gives materially better portfolios. It would then serve as a benchmark, while the CSP stays for coverage. |
| Six agents plus the Copilot (ADR-008) | Only components with a goal, state and policy are agents | Showing that Scenario or Backtest has genuinely autonomous behaviour |
| Monolith with in-process scheduler, single instance (ADR-001, 029) | Simplicity at this scale | A high-availability or multi-replica requirement. The ADR-029 scale-out path would then be built. |
| Price basis policy (ADR-030) | Honest labelling within the free quotas | The P0 spike result, or approval of Tiingo Power |
| James–Stein and Ledoit–Wolf defaults (ADR-016, Provisional) | Well-established literature on estimation error | EXP-03 results |
| CML lending-only (ADR-018) | Retail investors cannot borrow at rf | Instructor preference for the full textbook line. It is available as a toggle. |
| SSE rather than WebSockets (ADR-020) | Traffic is one-directional | A need for client-to-server streaming |
| No price-prediction ML (ADR-026) | Credibility, and the risk of overfitting | A course requirement for supervised prediction. The pending ML deck may contain one. |

**Known weak points, stated openly:**
- **Data:** until the P0 spike, total-return coverage for Tier S is unknown. On the worst branch, stocks outside the in-use set are price return, labelled (R1, ADR-030).
- **Deployment:** v1 has no high availability, because it is single-instance by design (R12, ADR-029).
- **Governance:** the hash chain gives tamper evidence, not protection against a DB superuser.
- **Methods:**
  - The James–Stein variant uses an average variance across assets, which is a simplification for heterogeneous assets.
  - Risk parity budgets hold exactly only without additional constraints.
  - HRP constraints are applied by projection.
- **Evaluation:** the usability study is small (5–8 people, a Should) and supports no significance claims.

**Where to look first:**
- `docs/DECISIONS.md` (30 ADRs, with the rejected alternatives)
- `docs/ARCHITECTURE.md` §4–6
- `docs/INTELLIGENCE_DESIGN.md` §2–5
- `docs/FINANCIAL_MODELS.md` §3–4
- `docs/MARKET_DATA_RESEARCH.md` §2–4 and §10

**Consistency checks run at the end of Phase 01.** Every FR, ADR, EXP and C-* ID referenced across the docs is defined, and every cross-reference between documents resolves. That was checked by grep, not by an automated linter. P0 should add a docs link-checker to CI.

---

## 14. Documentation files created

All files are in the repository root or `docs/`. All are untracked; nothing has been committed. Line counts are as of 2026-11-30, after ADR-029 and ADR-030 were incorporated.

| File | Lines | Contents |
|---|---|---|
| `CLAUDE.md` | 50 | Phase boundary, 10 non-negotiable rules, stack summary, environment notes |
| `AGENTS.md` | 120 | Tool-agnostic agent rules, doc map, canonical IDs, engineering rules, parallel-track ownership, testing expectations, prohibitions |
| `docs/PRODUCT_SPEC.md` | 243 | Vision, personas, MoSCoW scope, 112 FRs with acceptance criteria, journeys, non-goals |
| `docs/ARCHITECTURE.md` | 354 | Layers, topology, modules and imports, ER diagram and schema, API, frontend architecture, events, errors, observability, security, deployment, Windows workflow |
| `docs/COURSE_TRACEABILITY.md` | 230 | 126-row traceability matrix, rubric map, extraction limitations |
| `docs/MARKET_DATA_RESEARCH.md` | 380 | Provider evaluations with [V]/[S]/[U] tags, comparison matrix, recommendation, abstraction, freshness, validation, recovery, universe, P0 spikes |
| `docs/FINANCIAL_MODELS.md` | 393 | Formulas, estimation, O1–O9, CML, constraint catalogue, scenarios, backtesting, profile policy, MCDA, tolerances, limitations |
| `docs/INTELLIGENCE_DESIGN.md` | 735 | Agents (PEAS, environments, BDI, learning), blackboard, KR schemes, DSL, inference engine, meta-rules, rule catalogue, frames, semantic net, resolution, scripts, CSP, CBR, ML, analytics taxonomy |
| `docs/AI_COPILOT.md` | 230 | OpenRouter facts, model selection, loop, 20-tool registry, privacy, grounding verifier, security, LLM-off fallback, chat blocks, prompt policy |
| `docs/GOVERNANCE.md` | 204 | Principles to mechanisms, RBAC, autonomy matrix, decision records and hash chain, isolation, privacy, fairness, STRIDE, failure disclosure, KB release process, Governance Center |
| `docs/UI_UX_SPEC.md` | 351 | Design identity, tokens, typography, information architecture, components, page specs, journeys J1–J4, data visualisation, formatting, states, accessibility, responsive design, voice |
| `docs/EVALUATION_PLAN.md` | 246 | Test pyramid, datasets, correctness catalogue, EXP-01..10 and EXP-05b, usability, performance, quality gates, artefacts |
| `docs/IMPLEMENTATION_ROADMAP.md` | 366 | Dependency graph, tracks, P0–P9 with acceptance criteria, tests, demos, risks, gates; backlog; external dependencies |
| `docs/ACADEMIC_DELIVERABLES.md` | 171 | Deliverables D1–D11, bilingual title draft, report outline mapped to the rubric, figures F1–F18, presentation outline, demo script, integrity guidance |
| `docs/DECISIONS.md` | 423 | ADR-001..030 with status, context, decision, alternatives and consequences. ADR-029 (single instance) and ADR-030 (price basis) were added after the handover review. |
| `docs/REFERENCES.md` | 167 | Course materials, external academic references, pending lecture decks, official documentation URLs with verification status |
| `docs/PHASE_01_HANDOVER.md` | this file | Consolidated handover for independent architectural review |

**Unchanged inputs:** the six files in `references/` (course PDFs and the proposal PPTX).

---

*End of Phase 01. Phase 02 (P0) will not start without explicit user approval.*
