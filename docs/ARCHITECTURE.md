# Quantara: System Architecture

**Status:** Phase 01 design. Nothing here is implemented yet.

**Decisions:** cited as ADR-xxx and recorded in `docs/DECISIONS.md`.

## 1. Architectural goals (in priority order)

1. **Correctness.** Numbers come from tested, deterministic engines, and their provenance is visible.
2. **Inspectability.** Every recommendation can be traced: data, then facts, then rules, then solver, then agents, then explanation, then the human decision.
3. **Governance by construction.** State changes go only through approved proposals, and the audit trail is append-only.
4. **Graceful degradation.** The system stays fully functional without the LLM. It shows clear states when a data provider fails.
5. **Simplicity.** The backend is one process and one database (ADR-001, ADR-004). The structure is ready for the cloud.
6. **Parallel development.** Module contracts let separate tracks be built independently (`AGENTS.md` §6).

## 2. Layered view

This view merges two course diagrams: KR p3 (Data management, Model management, Knowledge-based, User interface layers) and AG p8 (Data, Model, Knowledge, Decision, Action, Governance layers).

```mermaid
flowchart TB
  subgraph L8["L8 · User Interface (React SPA)"]
    INV["Investor Experience<br/>Home · Markets · Portfolios · Profile · Copilot"]
    INS["Intelligence<br/>Inspector · Knowledge Base · Governance · Data Sources"]
  end
  subgraph API["FastAPI · REST + SSE · auth · RBAC"]
  end
  subgraph L7["L7 · Agent Coordination"]
    ORCH["ORCH (BDI)"] --- BB[("Blackboard / Working Memory")]
    MDA["MDA"] --- BB
    IPA["IPA"] --- BB
    RSK["RSK"] --- BB
    OPT["OPT"] --- BB
    MON["MON"] --- BB
    CPL["CPL (LLM)"] -->|tools| TOOLS["Tool Registry"]
  end
  subgraph L6["L6 · Governance"]
    GOV["RBAC · Policies · Decision Records (hash chain) · Approvals · DQ gates · LLM privacy filter"]
  end
  subgraph L5["L5 · Action"]
    ACT["Proposals · Approval workflow · Alerts · Portfolio versioning"]
  end
  subgraph L4["L4 · Decision"]
    CSP["CSP solver"] --- RANK["Utility + MCDA ranking"] --- EXPL["Explanation service"]
  end
  subgraph L3["L3 · Knowledge"]
    KB["Rules · Frames · Semantic net · Scripts · Policies (versioned)"] --- ENG["Inference engine (fwd/bwd/abductive)"]
    CBR["CBR case base"]
  end
  subgraph L2["L2 · Model Management"]
    AN["Analytics & estimation"] --- OPTM["CVXPY optimisation · HRP"] --- SCN["Scenarios"] --- BT["Backtests"]
  end
  subgraph L1["L1 · Data Management"]
    PR["Provider adapters (Alpaca · Tiingo · FRED · EDGAR · CoinGecko)"] --> VAL["Normalise · Validate · Calendar · Provenance · Freshness"] --> DB[("PostgreSQL")]
  end
  L8 <--> API
  API --> L7 & L6 & L5
  L7 --> L4 & L3 & L2 & L1
  TOOLS --> L2 & L3 & L4 & L5
  L5 --> L6
  OR["OpenRouter"] <--> CPL
```

## 3. Runtime topology

```mermaid
flowchart LR
  B["Browser (SPA)"] -- "HTTPS REST / SSE" --> APP
  subgraph APP["quantara-app container"]
    UV["Uvicorn + FastAPI"]
    WP["Worker pool (ProcessPool: solvers, backtests)"]
    SCH["APScheduler (EOD ingest, monitoring, retention)"]
    WS["Upstream stream manager (1× Alpaca WS)"]
  end
  APP --> PG[("PostgreSQL 16")]
  WS --> ALP["Alpaca"]
  APP --> TII["Tiingo"] & FRED["FRED"] & SEC["SEC EDGAR"] & CG["CoinGecko"] & ORT["OpenRouter"]
```

- **One backend process.** It runs the API, the scheduler, the upstream WebSocket and SSE fan-out (ADR-020).
- **CPU-heavy work runs in a `ProcessPoolExecutor`** so the event loop stays responsive. This covers bootstrap, frontier sweeps, CSP experiments and backtests. Long jobs are tracked in a `job` table and can be polled or streamed.
- **Scheduler jobs:**
  - EOD ingest at 18:45 ET on XNYS sessions, with a retry at 20:00 ET.
  - FRED rates daily.
  - Monitoring after ingest.
  - Monthly creation of CBR cases.
  - Data-quality report.
  - Session cleanup.
- **Single instance only (ADR-029).** The scheduler, the upstream stream, the event bus and the job runner are *singleton duties*, so v1 supports exactly one app instance.
  - At startup the app takes a Postgres advisory lock on a dedicated connection.
  - A second instance that cannot take the lock exits with a non-zero code.
  - If the lock connection is lost, the instance stops its singleton duties and `/readyz` turns not-ready.
  - The duties sit behind `Scheduler`, `QuoteStream`, `EventBus` and `JobRunner` interfaces, and `QUANTARA_ROLE` selects the process role (v1: `all` only).
- **Scale-out path (not built; ADR-029).** `api` replicas plus one `worker` replica that holds the lock, with `EventBus` over Postgres `LISTEN/NOTIFY`. Still no Redis.

## 4. Backend modules and boundaries

`backend/src/quantara/` is laid out as below. Arrows show the allowed import directions; import-linter enforces them in CI.

| Module | Responsibility | May import |
|---|---|---|
| `core` | Config (pydantic-settings), DB session, logging, errors, ids, clock; shared contract types (`types`: Metric, Source, Freshness, Adjustment/basis); return-basis policy (`basis`, ADR-031); process runtime and singleton guard (`runtime`, `singleton`, ADR-029) | — |
| `data` | Provider adapters, router, rate limiter, normalisation, validation, calendar, freshness, ingestion jobs | `core` |
| `universe` | Instrument registry, tiers, sectors, ETF holdings, semantic-net materialisation | `core`, `data` |
| `analytics` | Returns, metrics, estimation (pure) | `core` (types only) |
| `optimization` | CVXPY problems O1–O9, frontier, CML, diagnostics (pure) | `analytics` |
| `csp` | Model, solvers A0–A8, propagation, infeasibility explainer (pure) | `core` (types only) |
| `scenarios` | Shock propagation, rate shocks, historical replay (pure) | `analytics` |
| `backtest` | Walk-forward engine, PIT guard, costs (pure) | `analytics`, `optimization`, `csp` |
| `knowledge` | Fact model, rule DSL compiler, engine (forward/backward/abductive), frames, semantic net, scripts, resolution, KB versioning | `core` |
| `cbr` | Case base, retrieval, reuse, retain | `analytics`, `knowledge` |
| `agents` | Agent base, blackboard, messages, ORCH/MDA/IPA/RSK/OPT/MON, plan library | all engines, `data`, `universe`, `governance` |
| `copilot` | OpenRouter gateway, tool registry, context packer, grounding verifier, chat sessions | `agents`, `governance`, engines (through tools) |
| `governance` | Users, RBAC, policies, decision records and hash chain, approvals, audit, DQ registry, privacy filter | `core` |
| `portfolio` | Portfolios, versions, holdings, proposals, watchlists | `core`, `governance`, `universe` |
| `monitoring` | Schedules and alert persistence (MON agent logic lives in `agents`) | `agents`, `portfolio` |
| `api` | FastAPI routers, DTOs, SSE endpoints, dependency injection | everything above |

**Purity rule.** `analytics`, `optimization`, `csp`, `scenarios`, `backtest`, and the engine part of `knowledge` take explicit inputs. They must not import `data`, `api` or the DB session.

## 5. Data model

### 5.1 Core entities (ER overview)

```mermaid
erDiagram
  USER ||--o{ PORTFOLIO : owns
  USER ||--o| INVESTOR_PROFILE : has
  USER ||--o{ WATCHLIST : owns
  PORTFOLIO ||--o{ PORTFOLIO_VERSION : versions
  PORTFOLIO_VERSION ||--o{ HOLDING : contains
  PORTFOLIO ||--o{ CONSTRAINT_SET : has
  PORTFOLIO ||--o{ PROPOSAL : receives
  PROPOSAL ||--o| APPROVAL : decided_by
  INSTRUMENT ||--o{ PRICE_BAR_DAILY : has
  INSTRUMENT ||--o{ CORPORATE_ACTION : has
  INSTRUMENT ||--o{ ETF_HOLDING : "holds (look-through)"
  DECISION_SESSION ||--o{ AGENT_MESSAGE : logs
  DECISION_SESSION ||--o{ INFERENCE_TRACE : produces
  DECISION_SESSION ||--o{ DECISION_RECORD : records
  PORTFOLIO ||--o{ ALERT : triggers
  ALERT ||--o{ FEEDBACK : receives
```

### 5.2 Schema (PostgreSQL)

Conventions:
- Primary keys are UUIDv7.
- Every table has `created_at timestamptz` and `updated_at timestamptz`.
- User-owned tables carry `user_id` (the row-isolation key; see `docs/GOVERNANCE.md` §5).

**Market data:**

| Table | Key columns |
|---|---|
| `instrument` | `symbol` (unique per `type`), `name`, `type` (EQUITY/ETF/CRYPTO_SPOT/INDEX/RATE/CASH), `investable`, `asset_class`, `sector`, `sector_source`, `tracks`, `exchange`, `cik`, `inception_date`, `tier` (C/S/X), `active` |
| `price_bar_daily` | `instrument_id`, `session_date`, `open`, `high`, `low`, `close`, `volume`, `adj_close`, `adj_basis` (split_dividend/reconstructed/split_only; ADR-030), `provider_id`, `ingested_at`, `dq_status` (ok/flagged/quarantined); PK (`instrument_id`, `session_date`, `provider_id`) |
| `corporate_action` | `instrument_id`, `ex_date`, `type` (split/dividend), `ratio`, `amount`, `provider_id` |
| `rate_observation` | `series_id`, `obs_date`, `value`, `vintage`, `provider_id` |
| `etf_holding` | `etf_id`, `constituent_symbol`, `weight`, `as_of`, `source_url` |
| `reference_data` | `instrument_id`, `key` (effective_duration, expense_ratio, …), `value`, `source`, `as_of` |
| `fundamental_fact` | `instrument_id`, `concept`, `period`, `value`, `unit`, `filed`, `accession` |
| `provider_health` | `provider_id`, `ts`, `latency_ms`, `status`, `error` |
| `rate_budget` | `provider_id`, `window`, `used`, `limit`, `resets_at` |
| `data_quality_check` | `check_id`, `instrument_id`, `session_date`, `rule`, `result`, `details` |
| `dataset_snapshot` | `id`, `created_at`, `instruments_hash`, `bars_max_date`, `basis_coverage jsonb` (instrument count per basis), `description`. This is an immutable reference that analytics and decision records point to. |

**Users and portfolios:**

| Table | Key columns |
|---|---|
| `app_user` | `email`, `password_hash` (argon2id), `roles[]`, `display_name`, `pseudonym_id` (used in LLM context) |
| `session` | Server-side sessions (ADR-027) |
| `investor_profile` | `user_id`, `version`, `answers jsonb`, `tolerance_class`, `capacity_class`, `profile_class`, `derived_constraints jsonb`, `rulebase_version` |
| `watchlist` | `user_id`, `name` |
| `watchlist_item` | `watchlist_id`, `instrument_id` |
| `portfolio` | `user_id`, `name`, `base_currency='USD'`, `notional_amount`, `benchmark_instrument_id`, `status` |
| `portfolio_version` | `portfolio_id`, `version_no`, `created_by` (user/proposal), `proposal_id`, `note`, `snapshot_hash` |
| `holding` | `portfolio_version_id`, `instrument_id`, `weight`, `locked`, `amount`. Weights sum to 1 (enforced by a DB check via trigger, and in the domain model). |
| `constraint_set` | `portfolio_id`, `version`, `constraints jsonb` (typed by a JSON Schema), `priorities jsonb` |
| `proposal` | `portfolio_id`, `base_version_id`, `proposed_holdings jsonb`, `origin` (agent/copilot/user), `decision_session_id`, `status` (draft/pending/approved/rejected/expired/superseded), `expires_at` |
| `approval` | `proposal_id`, `user_id`, `decision` (approve/reject), `reason`, `ts` |

**Intelligence and governance:**

| Table | Key columns |
|---|---|
| `knowledge_artifact` | `kind` (rule/meta_rule/policy/frame/script/plan), `artifact_id`, `version`, `content jsonb`, `content_hash`, `status` (draft/active/retired), `author_id` |
| `rulebase_release` | `version`, `artifact_hashes jsonb`, `activated_at` |
| `decision_session` | `user_id`, `goal`, `portfolio_id`, `dataset_snapshot_id`, `rulebase_version`, `policy_version`, `estimation_config jsonb`, `status` |
| `agent_message` | `session_id`, `seq`, `sender`, `receiver`, `performative`, `content jsonb` |
| `agent_step` | `session_id`, `agent_id`, `seq`, `percepts`, `state_diff`, `decision`, `actions`, `duration_ms` |
| `inference_trace` | `session_id`, `engine`, `trace jsonb` |
| `csp_run` | `session_id`, `algorithm`, `params`, `counters jsonb`, `status`, `tree jsonb` (capped) |
| `optimization_run` | `session_id`, `problem`, `inputs_hash`, `result jsonb`, `diagnostics jsonb` |
| `decision_record` | `seq` (global, monotonic), `user_id`, `type`, `session_id`, `payload jsonb`, `prev_hash`, `hash`, `ts` (append-only; `docs/GOVERNANCE.md` §4) |
| `audit_event` | `actor`, `action`, `target`, `ip`, `ts`, `details` (security events) |
| `alert` | `user_id`, `portfolio_id`, `rule_id`, `severity`, `payload`, `status` |
| `feedback` | `alert_id` or `session_id`, `user_id`, `rating`, `action_taken`, `comment` |
| `learning_update` | `agent_id`, `user_id`, `param`, `old`, `new`, `evidence jsonb` |
| `cbr_case` | `as_of_month`, `features jsonb`, `outcomes jsonb`, `annotations jsonb` |
| `chat_session` | `user_id`, `title`, `model_id` |
| `chat_message` | `chat_session_id`, `role`, `content`, `blocks jsonb`, `tool_calls jsonb`, `grounding jsonb`, `usage jsonb`, `cost_usd` |
| `job` | `type`, `status`, `progress`, `result_ref`, `error` |

## 6. API contracts

- **Style.** REST under `/api/v1`, JSON only. The OpenAPI 3.1 spec is generated by FastAPI. The TypeScript client is generated from it (`openapi-typescript` and `openapi-fetch`).
- **Errors** use RFC 9457 problem+json (§9).

| Area | Endpoints (representative) |
|---|---|
| Auth | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` |
| Market | `GET /instruments?query=&type=&sector=&tier=`, `GET /instruments/{id}`, `GET /instruments/{id}/bars?start&end&adj`, `GET /instruments/{id}/metrics?window`, `GET /instruments/{id}/fundamentals`, `GET /market/status`, `GET /stream/quotes?symbols=` (SSE) |
| Watchlists | CRUD at `/watchlists` |
| Profile | `POST /profile/consultation` (start), `POST /profile/consultation/{id}/answer`, `GET /profile`, `PATCH /profile` (edit facts and re-derive), `GET /profile/explain?conclusion=` |
| Portfolios | CRUD at `/portfolios`, `GET /portfolios/{id}/versions`, `GET /portfolios/{id}/versions/{v}`, `POST /portfolios/{id}/analyze` (metrics and exposures), `POST /portfolios/{id}/impact` (asset-addition impact) |
| Risk | `POST /portfolios/{id}/risk/diagnose` (gives session, findings and trace id), `GET /portfolios/{id}/risk/why-change?from&to` |
| Optimize | `POST /portfolios/{id}/optimize` (problem, constraints, estimator; returns a job), `POST /portfolios/{id}/frontier`, `POST /csp/solve`, `POST /csp/explain-infeasibility` |
| Scenarios | `GET /scenarios/library`, `POST /portfolios/{id}/scenarios/run` |
| Backtest | `POST /backtests` (job), `GET /backtests/{id}` |
| Decisions | `POST /sessions` (goal), `GET /sessions/{id}`, `GET /sessions/{id}/trace`, `GET /sessions/{id}/events` (SSE) |
| Proposals | `GET /proposals?status=`, `GET /proposals/{id}` (diff), `POST /proposals/{id}/approve`, `POST /proposals/{id}/reject` |
| Alerts | `GET /alerts`, `POST /alerts/{id}/feedback` |
| Copilot | `POST /copilot/sessions`, `POST /copilot/sessions/{id}/messages` (SSE stream of tokens, tool events and blocks), `GET /copilot/sessions/{id}` |
| Knowledge | `GET /knowledge/artifacts?kind=`, `GET /knowledge/artifacts/{id}/versions`, `POST /knowledge/artifacts` (draft; `knowledge_engineer` role), `POST /knowledge/releases` (validate, test, activate), `GET /knowledge/semantic-net?root=` |
| Governance | `GET /governance/decision-records?filters`, `GET /governance/chain/verify`, `GET /governance/policies`, `GET /governance/data-quality`, `GET /governance/validation-results` (CI test and experiment summaries), `GET /governance/audit` (auditor role) |
| Data sources | `GET /data-sources` (capabilities, health, budgets, licences, attribution) |
| Jobs | `GET /jobs/{id}`, `GET /jobs/{id}/events` (SSE) |

**Every metric value is wrapped:**

```json
{ "value": 0.1432, "unit": "ratio", "as_of": "2026-11-27", "freshness": "END_OF_DAY",
  "source": {"dataset_snapshot": "ds_...", "provider": "alpaca", "basis": "split_dividend"}, "warnings": [] }
```

`source.basis` is required on every return-derived value. When it is `split_only`, the `<Metric>` component shows a "Price return" tag (ADR-030).

## 7. Frontend architecture

- **Routing.** TanStack Router uses file-based, type-safe routes and search params. URLs hold state such as portfolio, tab, window and the selected trace, so any view can be deep-linked; the Inspector links rely on this.
- **Server state.** TanStack Query handles caching, background refetch and invalidation on SSE events.
- **Client state.** Minimal (UI preferences, Copilot panel). Kept in React context or a small Zustand store, and never holding derived financial values.
- **Feature folders:** `features/{markets,portfolios,risk,optimize,scenarios,backtest,copilot,inspector,knowledge,governance,data-sources,profile}`.
- **Design system.** `design-system/` contains tokens (CSS variables), shadcn/ui components themed to tokens, chart themes, number formatting (`Intl.NumberFormat` with tabular figures), and freshness badges.
- **Performance budgets:**
  - Initial JS under 250 KB gzipped, with chart libraries code-split.
  - Interaction to next paint under 200 ms.
  - Virtualised tables for universes over 100 rows.

## 8. Event and monitoring architecture

- **Internal events.** An in-process async event bus with typed events:
  - `bars.ingested`
  - `dq.issue`
  - `quote.tick`
  - `session.step`
  - `proposal.created`
  - `proposal.decided`
  - `alert.raised`
  - `job.progress`

  Subscribers include MON, ORCH, SSE fan-out and decision recording.
- **Durability.** Events that matter for governance are persisted (decision records, alerts). Ephemeral events (ticks) are not.
- **Monitoring loop.** The flow runs from scheduler to MON:
  1. Recompute metrics for saved portfolios.
  2. Run the monitoring rules.
  3. Create alerts, plus a decision record.
  4. Notify via SSE, and in-app as well.

  Feedback then reaches the critic, and outcome labelling after 20 sessions feeds the learning element (`docs/INTELLIGENCE_DESIGN.md` §2.3, MON).

## 9. Error handling

All errors use problem+json with `type`, `title`, `status`, `detail`, `instance` and `trace_id`, plus a domain `code`:

| Code family | Examples | UI behaviour |
|---|---|---|
| `DATA_*` | `DATA_UNAVAILABLE`, `DATA_STALE`, `DATA_INSUFFICIENT_HISTORY`, `PROVIDER_RATE_LIMITED`; warning `DATA_BASIS_PRICE_ONLY` (ADR-030) | Explicit state with reason; never a number. The basis warning names the affected assets. |
| `MODEL_*` | `MODEL_INFEASIBLE` (with conflict set), `MODEL_SOLVER_FAILED`, `MODEL_UNBOUNDED`, `MODEL_NO_POSITIVE_EXCESS_RETURN` | Infeasibility explainer; diagnostics link |
| `CSP_*` | `CSP_INFEASIBLE`, `CSP_BUDGET_EXHAUSTED` (not infeasible!) | Distinguished explicitly |
| `KB_*` | `KB_RULE_INVALID`, `KB_RELEASE_TESTS_FAILED`, `KB_VERSION_MISMATCH` | Knowledge-engineer UI |
| `GOV_*` | `GOV_FORBIDDEN`, `GOV_APPROVAL_REQUIRED`, `GOV_PROPOSAL_STALE` (base version changed) | Approval UI |
| `LLM_*` | `LLM_UNAVAILABLE`, `LLM_BUDGET_EXCEEDED`, `LLM_INVALID_TOOL_CALL`, `LLM_UNGROUNDED` | Copilot falls back to deterministic summaries |

**Retry policy.** Retries apply only to idempotent upstream reads. Mutations use idempotency keys (`Idempotency-Key` header) on proposal approval and job creation.

## 10. Observability

- **Logs.** structlog JSON logs carrying `trace_id`, `user_pseudonym`, `session_id` and `agent_id`. No secrets, and no raw portfolio amounts at INFO level.
- **Request tracing.** A `trace_id` is propagated to agent steps, solver runs and LLM calls. OpenTelemetry export is optional (Could).
- **Metrics.** Exposed at a `/metrics` Prometheus endpoint (Could), and summarised on the Data Sources and Governance pages:
  - provider latency and errors
  - ingest lag
  - solver times
  - LLM tokens and cost
  - alert counts
- **Health.** `/healthz` reports liveness. `/readyz` checks the DB, the last ingest, the provider circuit-breaker summary, and that this instance holds the singleton lock (ADR-029).

## 11. Security boundaries

```mermaid
flowchart LR
  subgraph Browser["Untrusted: Browser"]
  end
  subgraph Backend["Trusted: Backend"]
    AUTHZ["AuthN/AuthZ + RBAC + row isolation"]
    PF["LLM privacy filter + tool permission gate"]
    SECRETS[".env secrets (server only)"]
  end
  subgraph External["Semi-trusted: Providers / OpenRouter"]
  end
  Browser -- "session cookie + CSRF" --> AUTHZ
  AUTHZ --> PF -- "minimised, pseudonymised context" --> External
  External -- "untrusted content (treated as data)" --> PF
```

1. **Secrets never reach the browser.** All provider and LLM calls are made server-side.
2. **Every query is scoped by `user_id`** through a repository layer. Isolation tests run in CI (`docs/GOVERNANCE.md` §5).
3. **LLM output and provider text are untrusted data.** They can never trigger state changes: tools can only create proposals.
4. **Input validation and transport.** Pydantic validates all inputs. Responses use CSP headers, HTTPS when deployed in the cloud, and a strict CORS allowlist.

The threat model is in `docs/GOVERNANCE.md` §8.

## 12. Deployment

| Environment | How | Notes |
|---|---|---|
| Local dev (Windows) | Postgres via `docker compose up db`. Backend: `uv run fastapi dev`. Frontend: `pnpm dev` (Vite proxy to the API). | Hot reload |
| Local demo | `docker compose up` (app image plus db). SPA built into the image. | Offline-capable `REPLAY` mode for resilience if the network fails during the demo |
| Private cloud (later) | Same image on a single VM or PaaS, with managed Postgres, TLS via reverse proxy, and secrets from the platform's secret manager | No code changes, **one replica only** (ADR-021, ADR-029). Platform autoscaling must be disabled. |
| Scaled-out (future, not built) | `api` replicas plus one `worker` replica, same image, selected by `QUANTARA_ROLE` | Needs the `LISTEN/NOTIFY` event-bus adapter and the role switch (ADR-029) |
| Public | Not planned | Gated by data licensing (ADR-012, ADR-013) |

**Image.** Multi-stage Dockerfile: (1) node build of the SPA, (2) Python wheels with uv, (3) slim runtime running as a non-root user.

## 13. Local development workflow (Windows)

1. **Prerequisites:** Git, Docker Desktop, `uv` (Python 3.12 managed), Node LTS with `pnpm`.
2. **Environment.** `cp .env.example .env`, then fill in keys locally. Keys are never committed and never pasted into chat.
3. **Start services.**
   - `docker compose up -d db`
   - `uv run alembic upgrade head`
   - `uv run python -m quantara.cli seed-universe`
   - `uv run python -m quantara.cli ingest --tier C`
4. **Run the app.** `uv run fastapi dev` and `pnpm --dir frontend dev`.
5. **Tests.**
   - Backend: `uv run pytest`
   - Frontend: `pnpm --dir frontend test`
   - End-to-end: `pnpm --dir frontend e2e`
6. **Experiments.** `uv run python -m experiments.run EXP-04 --seed 42` writes results to `experiments/results/`.

The exact commands will be finalised in P0. Until then, these are design targets.
