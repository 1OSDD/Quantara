# Implementation Roadmap (Phase 02 onward)

**Planning assumption.** There is no hard deadline; the user decided this on 2026-11-30. The roadmap is built for rapid, parallel delivery by AI coding agents with human review. Reliable vertical slices come first and optional enhancements later.

**Execution rule.** Phase 02 begins only on explicit user approval. Phases are ordered by dependency, not by calendar. Each phase ends with a **completion gate**, and the next phase that depends on it may not start until the gate passes. Phases that do not depend on each other run in parallel.

```mermaid
flowchart LR
  P0["P0 Foundations & spikes"] --> P1["P1 Data platform + Market Explorer"]
  P1 --> P2["P2 Analytics, Portfolios, Risk"]
  P1 --> P3["P3 Knowledge system + Profiling"]
  P1 --> P4["P4 Optimization + CSP"]
  P2 --> P5["P5 Agents + Governance"]
  P3 --> P5
  P4 --> P5
  P5 --> P6["P6 Copilot"]
  P5 --> P7["P7 Scenarios + Backtesting"]
  P5 --> P8["P8 Monitoring, learning, CBR, HRP/BL/MCDA"]
  P6 --> P9["P9 Evaluation campaign + polish + academic assets"]
  P7 --> P9
  P8 --> P9
```

**Parallel tracks.** Each track owns its directories (`AGENTS.md` §6). Tracks communicate through Pydantic schemas and the generated OpenAPI client.

| Track | Owner area | Active in |
|---|---|---|
| T-DATA | `data/`, `universe/` | P0–P1, P7 (long history), P8 (CBR features) |
| T-ENG | `analytics/`, `optimization/`, `csp/`, `scenarios/`, `backtest/` | P2, P4, P7, P8 |
| T-KNOW | `knowledge/`, `agents/`, `cbr/` | P3, P5, P8 |
| T-UI | `frontend/` (design system first) | P0 onward, continuously |
| T-CPL | `copilot/` | P6 (tool schemas start in P5) |
| T-GOV | `governance/`, `portfolio/` approvals | P0 (auth, audit), P2, P5 |

**Dependency flags used below:**
- 🔑 needs user-supplied free API key
- 💲 optional paid upgrade
- 🌐 external service
- ❓ unresolved decision

---

## P0 — Foundations and verification spikes

> **Status (2026-11-30): implemented; gate pending review.** The acceptance criteria below are met, with these exceptions:
> - `docker compose up` is unverified because Docker is not installed (F-12).
> - CI has not run yet, because no commit or push has been requested.
> - The ADR-030 branch needs Alpaca and Tiingo keys (F-01a).
>
> Evidence: `experiments/spikes/P0_SPIKE_RESULTS.md`, `docs/REVIEW_FINDINGS.md`, `docs/DEVELOPMENT.md`.

- **Objectives:**
  - Create a working skeleton with CI.
  - Resolve every [U]/[S] data claim that blocks P1.
  - Lock the design tokens.
- **Deliverables:**
  - Monorepo layout as in `docs/ARCHITECTURE.md` §4 and §7.
  - `pyproject.toml` (uv, Python 3.12), FastAPI app factory, settings, structlog.
  - Alembic baseline (users, sessions, audit_event, decision_record with hash chain).
  - Vite/React/TS app shell with router, the design-token CSS, and themed shadcn/ui primitives.
  - Docker Compose (db, app with one replica).
  - Singleton guard and process role (ADR-029):
    - an advisory lock at startup
    - `QUANTARA_ROLE=all`
    - `Scheduler`, `QuoteStream`, `EventBus` and `JobRunner` interfaces with in-process implementations
    - `/readyz` reports the lock state
  - Price-basis types (ADR-030): the `adj_basis` enum, `source.basis` in the metric wrapper, and the `DATA_BASIS_PRICE_ONLY` warning code.
  - GitHub Actions CI: lint, types, tests, import-linter, gitleaks, audit.
  - `.env.example` containing variable names only.
  - Spike notebooks or scripts in `experiments/spikes/` with written results.
- **Spikes** (from `docs/MARKET_DATA_RESEARCH.md` §10):
  - Alpaca: **total-return basis decision tree (R1, ADR-030)**, corporate actions, batch cap, IEX latest, crypto, WebSocket connection limit, terms 🔑
  - Tiingo: limits 🔑
  - FRED index series 🔑
  - SEC `sic` field 🌐
  - CoinGecko 🌐
  - iShares holdings CSV 🌐
  - Nasdaq Data Link 🌐
  - CVXPY + Clarabel wheels on Windows with Python 3.12 (ADR-023)
  - OpenRouter live model list, to make the shortlist 🔑🌐
- **Academic concepts:**
  - IDSS architecture layers (KR p3; AG p8) realised as module boundaries.
  - Governance foundations (AG p8).
- **Acceptance criteria:**
  - `docker compose up` gives a healthy app with login and an empty shell.
  - CI is green.
  - Decision-record chain verification works on test inserts.
  - Every spike has a written result, and the docs are updated (tags upgraded to [V] or ADRs revised).
  - The ADR-030 branch is recorded, with its reconciliation numbers.
  - A second app instance started against the same database exits without running any singleton duty.
- **Tests:**
  - settings secret masking
  - hash-chain tamper test
  - singleton guard: a second instance is refused; losing the lock stops the duties
  - auth and session tests
  - route-role declaration test
- **Demonstrable outcome:** login, then the app shell (light and dark), then the Governance "chain verified" check on seed records.
- **Risks:**
  - Docker Desktop is missing on a team machine (mitigation: native Postgres instructions).
  - Spikes disprove assumptions (mitigation: update ADR-012 before P1).
  - Alpaca provides no total-return data (mitigation: ADR-030 branches 3 and 4; optional Tiingo Power with approval).
- **Gate:** the verified provider matrix is committed in the docs; CI is green; the design tokens are reviewed.

## P1 — Data platform and Market Explorer (first vertical slice)

- **Objectives:** real market data flows end to end, with provenance and freshness, into a polished explorer.
- **Deliverables:**
  - `MarketDataProvider` interface; Alpaca, Tiingo, FRED and EDGAR adapters; router; rate limiter; circuit breakers.
  - Calendar (exchange_calendars).
  - Validation rules and the `data_quality_check` table.
  - Instrument registry with tiers C, S and X, plus sector sourcing (ADR-013).
  - Ingestion jobs (EOD and backfill), `dataset_snapshot` with basis coverage.
  - Total-return pipeline (ADR-030): reconstruction from dividends where needed, the Tiingo quota allocator for in-use instruments, and the reconciliation gate.
  - Upstream IEX stream manager with SSE fan-out.
  - The MDA agent in a minimal form: freshness state model and fallback rules.
  - UI pages: Markets Explorer, Asset detail (chart and metrics placeholders limited to *computed* basics), Watchlists, Data Sources, and the global market status pill.
- **Dependencies:** P0 gate.
- **Academic concepts:**
  - Data-driven IDSS and the data warehouse pipeline (KR p5–8).
  - Model-based reflex agent MDA (AG p54–56).
  - Data quality as governance (AG p8, p98: "poor-quality or stale data").
- **Acceptance criteria:**
  - Tier C ingested with long history (Tiingo).
  - Tier S ingested from 2016 (Alpaca).
  - Validation report generated, and reconciliation between Alpaca and Tiingo run.
  - Every Tier C series is total return. Every Tier S series has a recorded basis, and the basis coverage report is generated. No `split_only` value is shown without its "Price return" tag.
  - Freshness badges are correct in the open, closed, holiday and provider-down cases (EXP-09 subset).
  - FR-MKT-01/02/03/04/06/08 and FR-DAT-01/02 are met.
- **Tests:**
  - adapter tests with recorded fixtures
  - failure injection
  - calendar tests
  - validation rules
  - SSE integration
  - E2E: search, asset page, watchlist
- **Demonstrable outcome:** search "NVDA", open its page with a real chart and freshness badge, add it to a watchlist and watch the IEX live ticks, then stop the network to see `CACHED`/`STALE` labelling.
- **Risks:**
  - Rate limits during backfill (mitigation: batch requests, budget tracking, resumable jobs).
  - Sector licensing (❓ ADR-013).
- **Gate:** the data validation report has been reviewed; there are no unlabelled values; EXP-09 (P1 subset) passes.

## P2 — Analytics, Portfolios and Risk (second vertical slice)

- **Objectives:**
  - Users can build portfolios and see correct risk analytics.
  - Decision records v1 are in place.
- **Deliverables:**
  - The `analytics` engine (all metrics from `docs/FINANCIAL_MODELS.md` §2, estimation §3 excluding Black–Litterman) with golden and property tests.
  - Portfolio CRUD, versions and holdings validation.
  - The Workspace's Holdings and Risk tabs, without rule findings yet: metric grid, risk contributions, correlation heatmap, VaR/CVaR.
  - Asset-addition impact (FR-MKT-09) as metrics only.
  - The `Metric` component everywhere.
- **Dependencies:** P1.
- **Academic concepts:** model-driven DSS (KR p9); descriptive analytics.
- **Acceptance criteria:**
  - FR-PFB-01..07, 09, 10 met.
  - FR-RSK-01..05 met.
  - Golden tests pass against the independent spreadsheet values.
- **Tests:**
  - golden, property and performance tests
  - E2E: create a portfolio, edit it, and check that the metrics update
- **Demonstrable outcome:** build a 6-ETF portfolio and see correct metrics with provenance and the correlation structure.
- **Risks:** subtle return/annualisation errors (mitigation: an independent spreadsheet check by a different team member).
- **Gate:** engine coverage ≥ 90%; golden tests have been reviewed by two members.

## P3 — Knowledge system and Investor Profiling

- **Objectives:** a real symbolic reasoning layer with inspectable traces, plus the profiling consultation.
- **Deliverables:**
  - The rule DSL plus JSON Schema.
  - The compiler, working memory, forward and backward chaining, conflict-resolution strategies, meta-rules and trace schema.
  - Explanation facility (how, why, why-not).
  - Frames.
  - Semantic network, built from the universe and ETF holdings.
  - Resolution-based consistency checker.
  - The initial rule catalogue (`docs/INTELLIGENCE_DESIGN.md` §3.5) and policies (profile bands).
  - The IPA consultation.
  - The RSK agent (forward chaining and findings).
  - UI:
    - Profile flow.
    - Risk tab findings with "Why?".
    - Inspector v1: working memory, rule firings, proof trees.
    - Knowledge Base browse: rules, frames, semantic net.
- **Dependencies:** P1 (facts from data). Can run in parallel with P2 using fixture facts, then integrate.
- **Academic concepts:**
  - Production systems and the recognise-act cycle (KR p19–21).
  - Forward and backward chaining (KR p93–104).
  - Meta-rules and conflict resolution (KR p84–89).
  - Explanation facility (KR p21).
  - Propositional logic and resolution (KR p43–56, p74–77).
  - FOL patterns (KR p57–73).
  - Semantic networks (KR p106–122).
  - Frames (KR p123–137).
  - Deduction (KR p36).
  - Goal-based agent (AG p62–67).
  - Knowledge-based IDSS (KR p4).
- **Acceptance criteria:**
  - Lecture-example reproductions pass (`docs/EVALUATION_PLAN.md` §4.4).
  - FR-PRO-01..06, FR-RSK-08/09/11, FR-INS-02/04/05 and FR-KB-01..03 met.
  - Every rule has tests.
- **Tests:** engine unit and property tests, rule tests, profile fixtures, fairness invariance (initial).
- **Demonstrable outcome:** complete the consultation, ask "why are you asking?", get the profile class and proof tree, then see a concentration finding and open its firing trace.
- **Risks:**
  - Engine scope creep (mitigation: implement only the DSL features used by the catalogue).
  - Arbitrary thresholds (mitigation: policy YAML with rationale, per ADR-025).
- **Gate:** EXP-05 (rules-only arm) and EXP-05b have been run once with their results recorded.

## P4 — Optimization and CSP

- **Objectives:** a correct optimiser suite and an academically inspectable CSP solver, working together.
- **Deliverables:**
  - CVXPY problems O1–O7 and O9, frontier, tangency and CML, two-fund split, solver diagnostics, bootstrap stability.
  - CSP model, algorithms A0–A7 (A8 Should), counters, search-tree trace, infeasibility explainer (QuickXplain) and relaxations.
  - Stage A/B pipeline (ADR-017).
  - UI: the Optimize tab (frontier, alternatives, constraints editor, CSP panel, proposal *draft* view without approval yet) and the Inspector CSP explorer and optimiser diagnostics.
  - EXP-04 harness.
- **Dependencies:** P1, plus the P2 analytics estimation module. The CSP itself depends only on P0 and can start immediately.
- **Academic concepts:**
  - CSP formalism, backtracking, MRV, degree, LCV, FC, node and arc consistency, local search (CSP p4–87).
  - Utility-based agent foundations (AG p68–73).
  - Prescriptive analytics.
- **Acceptance criteria:**
  - FR-OPT-01..03, 05..12 and FR-CSP-01..05 met.
  - Optimisation correctness tests pass (`docs/FINANCIAL_MODELS.md` §4.5).
  - EXP-04 run with results stored.
- **Tests:** oracle, KKT, feasibility, CSP agreement, minimality, and lecture-example reproductions (map, 4-queens, 4-houses).
- **Demonstrable outcome:**
  - Optimise a portfolio under a sector cap and a cardinality limit, see the frontier and the CML, and inspect the active constraints.
  - Create infeasible constraints and see the conflict set and relaxations.
  - Compare the A1 and A5 counters in the explorer.
- **Risks:**
  - Max-Sharpe infeasibility when the excess return is ≤ 0 (handled explicitly).
  - Large CSP domains (mitigation: grid ≥ 2.5%, n ≤ 25, budgets).
- **Gate:** the oracle agreement suite passes; EXP-04 figures have been produced.

## P5 — Agents and Governance (integration phase)

- **Objectives:**
  - The full multi-agent decision loop, with human approval.
  - The Governance Center showing real records.
- **Deliverables:**
  - Blackboard, typed messages and the plan library (YAML scripts, `docs/INTELLIGENCE_DESIGN.md` §3.9).
  - ORCH (BDI deliberation, meta-rule plan selection, re-planning), with OPT utility ranking and the minimal-change alternative.
  - Proposal and approval workflow (L5).
  - Decision records for all types; policies registry.
  - Governance Center (FR-GOV-01..07), the Inspector session timeline and agent catalogue (FR-INS-01/03/09).
  - The Explanation service (templates).
  - Home page.
  - Onboarding journey J1 end to end.
  - IDOR and fairness suites complete.
- **Dependencies:** P2, P3, P4.
- **Academic concepts:**
  - Agentic decision loop (AG p7).
  - Single- vs multi-agent (p9).
  - HITL (p10).
  - BDI (p80–84).
  - Hybrid coordinator (p93–95).
  - Scripts (KR p138–144).
  - Governance layer (AG p8).
  - The team presentation topic.
- **Acceptance criteria:**
  - Journeys J1 and J2 pass E2E.
  - No state change without approval (spy test).
  - Chain verification is shown.
  - EXP-05 (hybrid arm) is run.
- **Tests:** agent behaviour tests (`docs/EVALUATION_PLAN.md` §4.5), governance suites, E2E.
- **Demonstrable outcome:** the full "Improve my portfolio" flow, from Risk findings to alternatives to CSP to approval, then the decision record and the Inspector timeline.
- **Risks:** integration complexity (mitigation: the contract-first schemas from earlier phases and the session pins in `docs/INTELLIGENCE_DESIGN.md` §2.2).
- **Gate:** J1, J2 and J4 pass; the governance tests are green.

## P6 — AI Copilot

- **Objectives:** a grounded, safe, context-aware conversational copilot.
- **Deliverables:**
  - OpenRouter gateway (streaming, fallbacks, provider prefs, budgets).
  - Tool registry (`docs/AI_COPILOT.md` §5).
  - Context packer and privacy filter.
  - Grounding verifier.
  - Chat UI (panel and page) with blocks and proposal approval.
  - LLM governance panel.
  - The EXP-08 harness with the model selected, and EXP-06 run.
- **Dependencies:** P5 (tools wrap agents and services). The gateway and verifier can be built in parallel from P2 onward.
- **External dependencies:**
  - 🔑🌐 OpenRouter key.
  - 💲 Paid model usage is recommended for reliable tool calling. Free `:free` models are limited to 20 req/min and 50/day, which is too low for EXP-08. The expected cost should be estimated and approved before running EXP-08.
- **Academic concepts:**
  - The LLM inside the IDSS (INTRO p25).
  - LLM ≠ agent (AG p11).
  - Agent risks: hallucination, tool permissions, automation bias (AG p98).
  - Explainability.
- **Acceptance criteria:**
  - FR-CPL-01..06 met.
  - Copilot gates in `docs/EVALUATION_PLAN.md` §6 met.
  - The LLM-off mode remains fully functional.
- **Tests:** mocked-provider unit tests, injection suite, payload privacy snapshots, E2E chat-to-proposal-to-approval.
- **Demonstrable outcome:** ask "Why is my portfolio risky and what should I change?" and get the tool calls, findings, a proposal block and an approval. Then view "what was sent" and the grounding markers.
- **Risks:**
  - Model variability (mitigation: the eval harness and fallbacks).
  - Cost (mitigation: caps).
- **Gate:** EXP-08 has selected the model; the injection tests show 0 state changes.

## P7 — Scenario Lab and Backtesting

- **Deliverables:**
  - The scenarios engine: conditional propagation, rate shocks with reference durations, historical replays, custom builder.
  - The backtest engine: walk-forward, PIT guard, costs, strategies.
  - UI tabs for both.
  - EXP-01, EXP-02, EXP-03 and EXP-10.
- **Dependencies:** P5. The engines themselves only need P2 and P4, so they can start earlier on T-ENG.
- **Academic concepts:** model-driven simulation (KR p9; INTRO p25 "simulation, utility, risk"); uncertainty disclosure.
- **Acceptance criteria:** FR-SCN-01..05 and FR-BKT-01..06 met; EXP-10 passes; EXP-01..03 have reported results.
- **Data note:** pre-2016 scenarios depend on Tiingo history for the core universe. Stock-level 2008 analysis needs 💲 Tiingo Power, which is optional and only with approval.
- **Gate:** the experiment results are stored and reviewed, including any negative findings.

## P8 — Monitoring and learning, CBR, HRP/BL/MCDA

- **Deliverables:**
  - MON agent: the scheduled loop, monitoring rules, alerts, feedback, critic outcome labelling, and the bounded learning element.
  - The `RebalancingReview` and `MarketStressEvent` scripts live.
  - CBR regime case base with the 4R cycle.
  - HRP (O8) and cluster facts.
  - Black–Litterman (Should).
  - TOPSIS MCDA.
  - "Why did risk change?" (abduction).
  - EXP-07.
- **Dependencies:** P5. CBR also needs long history from P7.
- **Academic concepts:**
  - Learning agent: performance element, critic, learning element, problem generator (AG p75–79).
  - Human-on-the-loop (p10).
  - Abduction (KR p38).
  - Induction (KR p37).
  - CBR (INTRO p9–10; [Ext] Aamodt & Plaza).
  - ML for knowledge extraction (syllabus, INTRO p10; [Ext]).
  - Bayesian estimation (BL; [Ext]).
  - Multi-criteria decision support (KR p10 mentions MCDS; [Ext] TOPSIS).
- **Acceptance criteria:** FR-MON-01..06, FR-RSK-10 and FR-OPT-13/14 met; EXP-07 reported; journey J3 passes.
- **Gate:** the learning-bounds safety tests pass under the adversarial feedback policy.

## P9 — Evaluation campaign, polish and academic assets

- **Deliverables:**
  - All experiments re-run on a frozen final snapshot.
  - Accessibility audit and fixes.
  - Performance tuning.
  - Usability study (Should).
  - `REPLAY` demo dataset and the offline demo mode.
  - Demo script rehearsal.
  - Report figures exported from Mermaid and experiment SVGs.
  - Traceability matrix finalised with code and test links.
  - Report and presentation drafts (`docs/ACADEMIC_DELIVERABLES.md`).
- **Acceptance criteria:** every quality gate in `docs/EVALUATION_PLAN.md` §6 is met; every Must FR is complete; the traceability rows for Must concepts are marked Implemented with links.
- **Gate:** the final demo dry run passes twice consecutively, including the network-off fallback.

---

## Cross-cutting backlog by priority

- **Must:** everything required for P0–P6 gates, plus FR-SCN and FR-BKT Musts (P7) and FR-MON Musts (P8).
- **Should:** HRP, BL, TOPSIS, FR-MKT-05 screener, overlap detection, risk-change abduction, KB authoring UI, decision re-run, usability study, RLS second line.
- **Could:** Shariah screen ❓, Prolog export of the rule base, OR-Tools CP-SAT reference in EXP-04, SAR display currency, Arabic localisation, OpenTelemetry.

## Explicit external dependencies and unresolved items

| Item | Type | Blocks | Resolution path |
|---|---|---|---|
| Alpaca, Tiingo and FRED API keys | 🔑 | P0 spikes, P1 | User creates free accounts and places the keys in `.env` locally |
| OpenRouter key and credits | 🔑💲 | P6 | User decides the budget. Cost estimate provided before EXP-08 |
| GICS sector-label stance | ❓ | P1 sector display | Team or instructor confirmation (ADR-013) |
| CoinGecko and Massive free-tier facts | 🌐 | Crypto fallback only | P0 spike |
| Missing lecture decks (CBR, Bayesian, ML, IDSS architecture) | ❓ | Traceability precision only | `docs/REFERENCES.md` §3. Add the decks when available |
| Tiingo Power ($30/mo) | 💲 | Stock-level pre-2016 analysis (optional) | Approval request with benefits and limits |
| Alpaca Algo Trader Plus ($99/mo) | 💲 | Consolidated real-time quotes (optional) | Approval request |
| Docker Desktop on team machines | — | Local Postgres | Native Postgres fallback docs |
