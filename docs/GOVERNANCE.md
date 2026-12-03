# Governance, Ethics, Security & Responsible AI

Governance is a core architectural layer (L6), not an appendix. The Intelligent Agents deck lists a governance layer as "authorization, audit, human approval, and safety controls" (AG p8). The team's assigned course presentation topic is *Ethics, Governance & Responsible AI for Ensuring Fairness, Privacy, and Security in IDSS* (Project Instructions p1). This document specifies the mechanisms Quantara implements. The Governance Center (FR-GOV-*) displays their **actual** outputs.

**What we do not claim:**
- No claim of regulatory compliance (SEC, FINRA, CMA or others).
- No guarantee of fairness or security.
- No claim that recommendations are suitable in any legal sense.

Quantara is an academic decision-support tool and does not give investment advice. Every claim below is backed by a mechanism and a test or measurement listed in `docs/EVALUATION_PLAN.md`.

---

## 1. Principles → mechanisms

| Principle | Mechanisms | Evidence shown in the Governance Center |
|---|---|---|
| Human oversight | Proposals require approval. Autonomy levels are set per action (§3). No execution capability exists. | Approval queue, approval history, autonomy matrix |
| Accountability | Decision records (§4) link every outcome to inputs, versions, agents and the human decision | Searchable decision log, chain verification status |
| Transparency and explainability | Inference traces, solver diagnostics, how/why/why-not explanations, model-limitation panels | Trace viewer; explanation coverage metric |
| Auditability and reproducibility | Hash-chained records, pinned dataset snapshots and rule/policy versions, re-run capability | "Re-run decision" result equals the original (diff shown) |
| Data provenance and quality | Provenance on every value, quality checks, freshness states, DQ gates (meta-rules) | Data-quality dashboard, quarantined bars, provider health |
| Privacy | Data minimisation, pseudonymisation for the LLM, no protected attributes, retention policy, user data export and delete | Privacy settings page; LLM context inspector ("what was sent") |
| Security | AuthN, RBAC, row isolation, secrets handling, tool permission gate, input validation, rate limits | Security test results from CI; audit events |
| Fairness | No protected attributes, counterfactual invariance tests, consistency tests, profile-logic review | Fairness test results (§7) |
| Uncertainty disclosure | Estimates labelled; bootstrap stability; scenario caveats; freshness badges | Limitation panels; stability badges |
| Responsible recommendations | Profile-capacity caps; warnings on overrides; no "safe" labels by asset class; no guarantees | Override log; rule RSK-SAFE-001 test |
| Policy enforcement | Versioned policies drive constraints and rules; violations block proposals unless explicitly overridden | Policy registry with versions and diffs |
| Model and tool validation | Engine golden tests, solver checks, Copilot tool eval (EXP-08), rule release tests | Validation results page (latest CI and experiment summaries) |

## 2. Roles and authorisation (RBAC)

| Role | Can | Cannot |
|---|---|---|
| `investor` | Manage own profile, portfolios, watchlists; run analyses; approve or reject own proposals; use Copilot | See others' data; edit the knowledge base; read the global audit log |
| `knowledge_engineer` | Draft, test and release rules, policies, frames and scripts; view anonymised rule statistics | Approve investors' proposals; see their portfolios |
| `auditor` | Read decision records (pseudonymised), audit events, chain verification, validation results | Modify anything |
| `admin` | Manage users and roles, provider configuration (not secret values in the UI), retention jobs | Read secrets through the UI |

The roles are enforced in the API dependency layer. Every route declares `required_roles`, and a test asserts that every route has a declaration (no default-open routes).

## 3. Autonomy matrix (human oversight)

The levels follow AG p10: human-in-the-loop (HITL), human-on-the-loop (HOTL), and human-out-of-the-loop (HOOTL). Autonomy is "earned through evidence and evaluation" and is decided by risk, reversibility and financial impact.

| Action | Actor | Autonomy | Rationale |
|---|---|---|---|
| Fetch, validate or quarantine data | MDA | HOOTL (bounded) | Reversible, no user impact beyond labelling |
| Compute analytics, diagnoses, scenarios | Engines, RSK | HOOTL | Read-only, deterministic |
| Create alert, open review session | MON | HOTL | No state change to portfolios; user can tune or disable |
| Adapt monitoring thresholds | MON learning element | HOTL, bounded by policy min/max, logged and reversible | Affects alerting only |
| Create a Proposal | OPT, ORCH, CPL, user | HITL | Draft only |
| Apply a Proposal (new portfolio version) | User only | HITL, explicit approval | Persistent change |
| Override a policy limit (e.g. exceed profile crypto cap) | User only | HITL with a warning and a mandatory reason, recorded | Responsible-recommendation safeguard |
| Release a knowledge-base version | Knowledge engineer | HITL, tests must pass | Changes system behaviour |
| Execute trades | Nobody | Not supported | Out of scope by design |

## 4. Decision records (accountability and reproducibility)

**Record types:**
- `recommendation`
- `proposal_created`
- `proposal_decided`
- `policy_override`
- `alert_raised`
- `alert_feedback`
- `learning_update`
- `kb_release`
- `copilot_tool_call` (for compute and propose permissions)
- `profile_derived`
- `constraint_relaxation_applied`

```json
{
  "seq": 10423, "id": "dr_...", "type": "proposal_decided", "ts": "2026-12-14T15:02:11Z",
  "user_pseudonym": "u_7f3c", "session_id": "ds_...", "proposal_id": "pr_...",
  "inputs": { "portfolio_version": "pv_...", "profile_version": 3, "constraint_set_version": 2,
              "dataset_snapshot_id": "snap_2026-12-12", "estimation_config_hash": "..." },
  "versions": { "app": "0.9.0", "rulebase": "2026.12.1", "policy": "2026.12.0",
                "engines": {"optimization": "1.3.0", "csp": "1.1.0"}, "llm_model": "<id or null>" },
  "evidence": { "trace_ids": ["it_..."], "optimization_run": "or_...", "csp_run": "cr_...",
                "findings": ["RSK-CONC-001@NVDA"], "freshness_summary": {"END_OF_DAY": 14} },
  "outputs": { "proposed_weights_hash": "...", "metrics_delta": {"vol": -0.021} },
  "explanation_ref": "ex_...", "human": { "decision": "approve", "reason": "..." },
  "prev_hash": "9c1e...", "hash": "a44b..."
}
```

**Hash chain:**
- The hash is `SHA-256(canonical_json(record_without_hash) ‖ prev_hash)`. Canonical JSON means sorted keys, UTF-8 encoding and no whitespace (RFC 8785-style).
- The table is append-only. The application DB role has `INSERT` and `SELECT` only on `decision_record`, enforced by a migration. Updates and deletes are revoked.
- `GET /governance/chain/verify` recomputes the chain. It reports the first broken link, if any. A nightly job runs the same check and records the result.
- **Limitation, stated openly:** this gives tamper *evidence* against application-level modification. It does not protect against a DB superuser. An optional mitigation is periodic export of the chain head hash to a file, or a signed release artifact.

**Re-run:** `POST /governance/decision-records/{id}/rerun` re-executes the deterministic part using the pinned snapshot and versions. It returns a diff against the original. LLM text is excluded from determinism claims.

## 5. Data isolation and security controls

1. **Row isolation.**
   - All user-owned tables are accessed through repositories that require a `UserContext`.
   - A test suite creates two users and attempts cross-access on every endpoint (IDOR tests). Every attempt must return 404 or 403.
   - Postgres row-level security is an optional second line (Should, P5).
2. **Authentication.**
   - Passwords are hashed with argon2id.
   - Sessions use httpOnly, SameSite=Lax cookies, with session rotation on login.
   - Mutating requests require a CSRF token.
   - Login is rate-limited, with lockout backoff.
3. **Secrets.**
   - API keys are stored in `.env` (gitignored), or in the platform secret manager in the cloud.
   - Keys are loaded via pydantic-settings `SecretStr`, which is never logged or serialised.
   - Pre-commit secret scanning (gitleaks) and a CI scan are set up in P0.
   - The UI shows only configured and not-configured status per provider.
4. **Input validation.**
   - All API inputs are validated by Pydantic.
   - Size limits apply to uploads, if any; CSV import of holdings is a Could.
   - The rule DSL is validated by JSON Schema.
   - Rule conditions cannot execute code. Procedural attachments map only to a registry of whitelisted engine functions.
5. **Transport and headers.**
   - HTTPS in the cloud.
   - Strict CSP, `X-Content-Type-Options`, `Referrer-Policy`, and a frame-ancestors restriction.
   - CORS is restricted to the app origin.
6. **Dependency hygiene.**
   - Lockfiles: `uv.lock` and `pnpm-lock.yaml`.
   - `pip-audit` and `pnpm audit` run in CI.
   - Renovate is optional.
7. **LLM tool gate.** See `docs/AI_COPILOT.md` §5 and §8.

## 6. Privacy

| Practice | Implementation |
|---|---|
| Data minimisation | The profile collects only decision-relevant facts (`docs/INTELLIGENCE_DESIGN.md` §4). No protected attributes. Age is optional and used only to suggest a horizon. |
| Pseudonymisation for external processing | LLM context uses `pseudonym_id`, never name or email. Absolute amounts are not sent by default. Each Copilot message has a "View what was sent" inspector. |
| Provider privacy controls | OpenRouter `data_collection: "deny"`; optional ZDR (`zdr: true`); account-level training opt-out (operator task) |
| Purpose limitation | Feedback is used only for MON threshold adaptation and aggregate rule-quality statistics |
| Retention | Chat messages kept 90 days by default (configurable). Decision records retained for the project lifetime (the audit purpose). Sessions expire after 7 days idle. |
| User rights | Export all own data as JSON; delete account. Decision records are retained pseudonymised (the account deletion itself is recorded, and personal fields are erased from user tables); disclosed to the user. |
| Market data licences | Attribution notices (FRED, TradingView Lightweight Charts, CoinGecko if used). Free-plan "internal use" terms mean private deployment only (ADR-012, ADR-021). GICS ownership disclosed (ADR-013). |

## 7. Fairness

In a single-investor robo-advisory setting, fairness means that **equal decision-relevant inputs receive equal treatment, and irrelevant attributes do not influence outcomes.** Quantara cannot measure demographic disparities, because it collects no protected attributes. It therefore uses these mechanisms:

1. **Exclusion by design.** No gender, nationality, religion or ethnicity fields. A schema test fails if such fields are added to the profile model.
2. **Counterfactual invariance tests.**
   - Generate profile pairs that differ only in non-decision fields: display name, pseudonym, account creation date, UI language, and the order in which answers were given.
   - Assert an identical profile class, identical derived constraints and an identical recommendation (bitwise-equal weights given the same snapshot).
3. **Consistency (individual fairness) tests.**
   - For profiles at distance ≤ 1 answer step, the recommended risk class differs by at most 1.
   - The ex-ante volatility of recommended portfolios is monotone non-decreasing in profile class (property test).
4. **Proxy review.** The knowledge engineer documents every profile question's purpose and checks whether it could act as a proxy for a protected attribute. For example, "income stability" could correlate with employment type. The rationale is recorded in the policy YAML.
5. **Optional Shariah screen (Could).** It is offered as a user-selected restriction, never inferred. It is labelled "approximate screening based on public financial ratios; not a religious certification".

These tests support an honest, narrow claim: *the implemented logic is invariant to the tested irrelevant attributes*. They do not support a general fairness claim.

## 8. Threat model (STRIDE summary)

| Threat | Asset | Example | Control | Test |
|---|---|---|---|---|
| Spoofing | Accounts | Session theft | httpOnly cookies, rotation, CSRF | Auth tests |
| Tampering | Decision records, rules | Edit history to hide an override | Append-only grants, hash chain, KB release tests | Chain-verify test; DB grant test |
| Repudiation | Approvals | "I never approved that" | Approval decision record with session and time | Record completeness test |
| Information disclosure | Portfolios, profile | IDOR; leakage to LLM | Row isolation; privacy filter; context inspector | IDOR suite; LLM payload snapshot tests |
| Denial of service | Providers, LLM budget | Copilot loop; rate-limit exhaustion | Iteration caps, budgets, rate limiters, circuit breakers | Load and abuse tests |
| Elevation of privilege | State changes | Prompt injection telling the Copilot to apply changes | No write tools; permission gate; proposals need human approval | Injection eval set in EXP-08 |

## 9. Explicit failure states and limitations disclosure

- Unavailable or stale data produces explicit states (`docs/MARKET_DATA_RESEARCH.md` §6). It never produces fabricated values.
- Each feature page has a "Model limitations" panel listing the relevant items from `docs/FINANCIAL_MODELS.md` §11.
- Every recommendation carries the line: "Decision support only — not investment advice; estimates are based on historical data and may not reflect future results."

## 10. Policy and knowledge versioning

- Policies (profile bands, rule thresholds, DQ thresholds, MON bounds) are YAML artifacts with semver, an author, a rationale per parameter and a source tag (ADR-025).
- **Release process:** draft → schema validation → unit tests → shadow evaluation on the scenario set (diff of findings against the active release) → approval by a second team member → activation.
  - Activation writes a `kb_release` decision record.
  - Rollback activates the prior release. It never edits that release.

## 11. Governance Center contents (what is displayed)

All figures on this page are computed from live records. No illustrative or hand-made numbers are shown.

1. **Overview:**
   - chain status (last verified time and result)
   - pending approvals
   - recent overrides
   - DQ status
   - provider health
   - active rulebase and policy versions
2. **Decision log:** filterable (type, date, portfolio). Each entry links to its trace and evidence.
3. **Approvals:** the queue and history.
4. **Policies and knowledge versions:** with diffs.
5. **Data quality:** checks, quarantines, reconciliation results.
6. **Validation results:**
   - latest CI test summary (engine golden tests, isolation tests, fairness tests)
   - experiment summaries (EXP-01 to EXP-10) with dates and data snapshot IDs
7. **LLM governance:**
   - model in use
   - eval results
   - token and cost usage
   - grounding rate
   - injection-test pass rate
8. **Audit events:** visible to the auditor role.
