# AGENTS.md: Development Instructions for Coding Agents

These instructions apply to any coding agent (Claude Code, Cursor, Codex, and others) and to human contributors. Tool-specific notes live in `CLAUDE.md`.

## 1. Project in one paragraph

Quantara is an investment decision support platform. It combines four kinds of decision support:

- data-driven: market data and analytics
- model-driven: optimization, risk, scenarios and backtests
- knowledge-driven: production rules, frames, a semantic network and scripts
- agentic: six cooperating agents plus an LLM copilot

It has two experiences. The **Investor Experience** is a polished product. The **Intelligence Inspector** shows the real internal reasoning: facts, rules, traces, CSP search, optimiser diagnostics and governance records.

Quantara supports human decisions. It never executes trades or guarantees outcomes.

## 2. Status

- **Phase 01 (Research and Architecture)** is complete. Its outputs are the docs listed below.
- **Phase 02+** follows `docs/IMPLEMENTATION_ROADMAP.md` (P0 to P9) and starts only on explicit user approval.

## 3. Documentation map (source of truth)

| Need | Document |
|---|---|
| What to build, and the acceptance criteria | `docs/PRODUCT_SPEC.md` (requirement IDs `FR-*`) |
| How it fits together | `docs/ARCHITECTURE.md` |
| Why it was built this way | `docs/DECISIONS.md` (`ADR-*`) |
| Course mapping | `docs/COURSE_TRACEABILITY.md` (`C-*`) |
| Data providers and freshness | `docs/MARKET_DATA_RESEARCH.md` |
| Formulas and assumptions | `docs/FINANCIAL_MODELS.md` |
| Agents, knowledge representation, inference, CSP | `docs/INTELLIGENCE_DESIGN.md` |
| LLM copilot | `docs/AI_COPILOT.md` |
| Governance, security, privacy | `docs/GOVERNANCE.md` |
| Design system and pages | `docs/UI_UX_SPEC.md` |
| Tests and experiments | `docs/EVALUATION_PLAN.md` (`EXP-*`) |
| Phases and gates | `docs/IMPLEMENTATION_ROADMAP.md` (`P0`–`P9`) |
| Report, presentation and demo | `docs/ACADEMIC_DELIVERABLES.md` |
| Citations and pending lecture material | `docs/REFERENCES.md` |

If code and docs disagree, stop and reconcile them. Update the doc in the same change, or raise the conflict. Never let them silently drift.

## 4. Canonical identifiers (use them exactly)

- **Agents:** `ORCH` Orchestrator, `MDA` Market Data Agent, `IPA` Investor Profiling Agent, `RSK` Risk Agent, `OPT` Optimization Agent, `MON` Monitoring Agent, `CPL` Copilot Agent. Scenario, Backtest and Explanation are **services/tools, not agents** (ADR-008).
- **Layers:**

  | ID | Layer |
  |---|---|
  | L1 | Data Management |
  | L2 | Model Management |
  | L3 | Knowledge |
  | L4 | Decision |
  | L5 | Action |
  | L6 | Governance |
  | L7 | Agent Coordination |
  | L8 | User Interface |

- **Freshness states:** `LIVE`, `DELAYED`, `END_OF_DAY`, `MARKET_CLOSED`, `STALE`, `CACHED`, `UNAVAILABLE`, `REPLAY`.
- **Priorities:** MoSCoW (`Must`, `Should`, `Could`, `Won't`). `P0`–`P9` refers only to roadmap phases.

## 5. Engineering rules

### 5.1 Correctness and honesty
1. **No fabricated data, metrics or AI output.**
   - Hardcoded financial values are allowed only in test fixtures that are clearly labelled.
   - Demo data must come from real providers or a watermarked `REPLAY` dataset.
2. **Deterministic engines own all numbers.** The LLM receives engine results and explains them. A grounding verifier checks the numbers the LLM states (`docs/AI_COPILOT.md` §7).
3. **Pure engines.**
   - Modules `analytics`, `optimization`, `csp`, `scenarios`, `backtest` and `knowledge/engine` take typed inputs and return a typed result plus a trace.
   - They do no DB access, no network calls and no wall-clock reads. Time is passed in.
4. **Point-in-time discipline.** Backtests and estimators receive data through an `as_of` accessor that raises if anything after `as_of` is accessed.
5. **Failure is explicit.** Return typed errors (see `docs/ARCHITECTURE.md` §9). Never swallow exceptions, and never return a plausible-looking default.

### 5.2 Security and approval
6. **Human approval for state changes.** LLM tools and agents may only create `Proposal` records. Applying a proposal requires an authenticated user action.
7. **Secrets.**
   - `.env` only. Never commit, print or log keys, and never send them to the browser.
   - Never ask the user to paste keys into chat.
8. **Privacy.** Data sent to the LLM is minimised and pseudonymised (`docs/GOVERNANCE.md` §6).

### 5.3 Versioning and traceability
9. **Versioned knowledge.** Rules, policies, frames and scripts are YAML under `backend/knowledge/`. Any change bumps the version and needs passing rule tests.
10. **Traceability.** When you implement a course concept, update its row in `docs/COURSE_TRACEABILITY.md`: set the status, link the code path and link the test.

## 6. Workflow
- **Branching:** branch per task (`feat/<phase>-<slug>`). Commit only when asked. Keep PRs small and vertical.
- **Contract first:**
  1. Define Pydantic schemas.
  2. Have the OpenAPI spec regenerate the TypeScript client (`openapi-typescript`).
  3. The frontend consumes only the generated types.
- **Definition of done:**
  - tests pass (unit, property, integration as applicable)
  - lint and types are clean
  - acceptance criteria from the FR are met
  - traceability is updated
  - no TODO placeholders that fake behaviour
  - the UI shows loading, empty, error and freshness states
- **Parallel tracks.** These can proceed concurrently once the P1 contracts exist:
  - **Data:** `data/`, `universe/`
  - **Engines:** `analytics/`, `optimization/`, `csp/`
  - **Knowledge and Agents:** `knowledge/`, `agents/`
  - **Frontend:** `frontend/`
  - **Copilot:** `copilot/`
  - **Governance:** `governance/`

  Each track owns its directory. Cross-track changes go through schema and contract changes reviewed together.

## 7. Testing expectations (summary of `docs/EVALUATION_PLAN.md`)
- **Backend:** `pytest` and `hypothesis`. Engines need ≥ 90% line coverage. Golden tests come from hand-computed or independent-oracle values.
- **Frontend:** `vitest` and Testing Library. Playwright handles end-to-end tests and `axe-core` handles accessibility.
- **Experiments:** scripts under `experiments/` with fixed seeds, pinned data snapshots, and outputs written to `experiments/results/` together with the run config.

## 8. Things not to do
- Do not add microservices, Redis, Kafka, an agent framework (LangChain/LangGraph/CrewAI), Next.js or another database without a new ADR.
- Do not run exhaustive combinatorial search over the full universe. CSP inputs are capped at about 25 candidate assets.
- Do not present index levels (SPX, NDX, DJI) as purchasable. Use tracking ETFs labelled as proxies.
- Do not label any asset or portfolio "safe" because of its asset class.
- Do not claim GICS licensing, regulatory compliance, fairness guarantees or security guarantees.
