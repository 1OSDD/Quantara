# Intelligence Design: Agents, Knowledge Representation, Inference, CSP

This document specifies the "Building the Intelligence" part of Quantara. That part carries 18 of the 40 project marks (Project Instructions p3; Course Intro p16).

**Course page references:**

| Deck | Abbreviation |
|---|---|
| Intelligent Agents | AG |
| Knowledge Representation | KR |
| Constraint Satisfaction Problems | CSP |
| Course Introduction | INTRO |

**External sources** are marked **[Ext]**; full citations are in `docs/REFERENCES.md`.

---

## 1. Hybrid IDSS overview

Quantara combines four kinds of decision support (KR p4–10; AG p4):

| Kind | Quantara components | Course anchor |
|---|---|---|
| Data-driven | Market data, validation, descriptive analytics, Market Explorer | KR p5–8 |
| Model-driven | Estimation, optimisation, scenarios, backtests | KR p9 |
| Knowledge-driven | Production rules, frames, semantic network, scripts, inference engine, explanation facility | KR p4, p17–21 |
| Agentic | Agents ORCH, MDA, IPA, RSK, OPT, MON, CPL, running the Perceive→Reason→Plan→Decide→Act→Monitor→Learn loop | AG p4, p7 |

### 1.1 Responsibility boundaries (who decides what)

| Concern | Owner | Never done by |
|---|---|---|
| Prices, returns, metrics, optimisation, scenario P&L | Deterministic engines (L2) | The LLM |
| Risk diagnoses, suitability conclusions, policy violations | Rule engine (L3), with conclusions traceable to fired rules | The LLM; ad-hoc code |
| Discrete feasibility and structure | CSP solver (L4) | The LLM |
| Choosing among alternatives | OPT agent's utility function plus a user-weighted comparison across criteria (MCDA) (L4) | The LLM |
| Workflow selection, coordination, approval gating | ORCH (L7) with meta-rules | The LLM |
| Natural-language explanation, intent parsing, conversation | CPL (LLM), grounded in tool results; template explanations when the LLM is off | Engines (they emit structured data, not prose) |
| Persistent changes | Human, via an approved Proposal (L5/L6) | Any agent or LLM |

This follows INTRO p25: "An LLM can … be embedded inside an IDSS rather than being the entire IDSS". The pipeline there runs from the LLM layer, through the decision analytics layer, to the human decision maker.

---

## 2. Agents

### 2.1 Common agent contract (`agents/base.py`)

```python
class Agent(Protocol):
    id: AgentId                         # ORCH | MDA | IPA | RSK | OPT | MON | CPL
    architecture: AgentArchitecture     # e.g. "model-based reflex" (for Inspector display)
    def perceive(self, env: PerceptSource) -> list[Percept]: ...
    def update_state(self, percepts: list[Percept]) -> None: ...     # internal model (AG p54)
    def decide(self) -> Decision: ...                                 # policy: rules / plan / utility
    def act(self, decision: Decision) -> list[Action]: ...            # messages, proposals, alerts, tool calls
    def learn(self, feedback: Feedback) -> LearningUpdate | None: ... # only MON implements non-trivially
```

Every cycle emits an `AgentStep` trace with these fields:

- percepts
- state diff
- candidate decisions
- selected decision with reason
- actions
- duration

The Inspector renders these traces (FR-INS-03).

**Agent function versus agent program** (AG p14, 42). The agent function is the mapping from percept sequence to action, and it is documented per agent below. The agent program is the class that implements it.

### 2.2 Coordination: blackboard and messages

- **Blackboard.** It is the shared working memory for one decision session, persisted as `decision_session` rows. Agents read facts from it and post facts and messages to it. This realises the "Fact Base / Short-term memory" of KR p18–19 at the multi-agent level.
- **Message types.** Typed messages are inspired by speech-act performatives (FIPA-ACL **[Ext]**; the AG deck does not cover communication languages):
  - `inform(fact)`
  - `request(task, args)`
  - `propose(proposal)`
  - `refuse(reason)`
  - `failure(error)`
  - `done(result)`

  Each message has `sender`, `receiver`, `conversation_id`, `in_reply_to` and a timestamp, and is logged.
- **Concurrency.** ORCH schedules agent tasks. Independent tasks, such as RSK diagnosis and MDA freshness checks, run in parallel in the worker pool. ORCH merges their results deterministically.
- **Single-agent versus multi-agent per workflow** (AG p9: advantages are specialization, modularity and parallel analysis; challenges are coordination overhead, inconsistent assumptions and communication errors).

  | Workflow | Architecture | Justification |
  |---|---|---|
  | Portfolio review / build / improve | Multi-agent (ORCH + MDA + RSK + OPT, plus IPA when the profile is missing) | Role separation lets RSK conclusions and OPT alternatives be verified independently. MDA freshness gates prevent cascading errors (AG p98). |
  | Profiling consultation | Single agent (IPA) | Sequential dialogue; no benefit from parallel work |
  | Monitoring | Single agent (MON) invoking RSK rules as a service | Periodic and autonomous within bounds |
  | Chat | Single LLM agent (CPL) using the others via tools | ADR-010; avoids multi-LLM inconsistency |

- **Consistency of assumptions.** Each session pins the following, and every agent reads these pins:
  - `dataset_snapshot_id`
  - `estimation_config`
  - `policy_version`
  - `rulebase_version`

  This removes the "inconsistent assumptions" failure mode noted on AG p9.

### 2.3 Agent specifications

Environment classifications follow AG p34–40. Quantara's market environment is:

| Dimension | Classification | Reason |
|---|---|---|
| Observability | Partially observable | Future returns and other traders' intentions are hidden |
| Determinism | Stochastic | |
| Episodic or sequential | Sequential | Decisions affect future portfolios |
| Static or dynamic | Dynamic during sessions; semi-dynamic after close | |
| Discrete or continuous | Continuous | Prices and weights. The CSP discretizes on purpose. |
| Number of agents | Multi-agent | Other market participants compete, but Quantara does not model them. Its internal agents cooperate (AG p39). |

Each agent's own task environment is classified below.

#### ORCH: Orchestrator Agent (BDI deliberative coordinator)

Course anchors: AG p80–84 (BDI) and p93–95 (hybrid/coordinator).

- **PEAS.**
  - *Performance measure:*
    - completed sessions with a valid, explained recommendation
    - zero unapproved state changes
    - plan success rate
    - latency
  - *Environment:* the blackboard, user goal requests, and agent messages.
  - *Actuators:* requests to agents, plan steps, proposals routed to the approval queue, and session status.
  - *Sensors:* user goal events, agent messages, governance gates, MDA freshness facts.
- **Environment.** Fully observable (the blackboard), deterministic, sequential, semi-dynamic, discrete, cooperative multi-agent.
- **Beliefs.** Facts on the blackboard: profile, portfolio frame, freshness status, risk diagnoses, alternatives.
- **Desires.** The user goal: `REVIEW_PORTFOLIO`, `BUILD_PORTFOLIO`, `IMPROVE_PORTFOLIO`, `EVALUATE_ASSET_ADDITION`, `RESPOND_TO_ALERT`, and policy obligations such as "never recommend on stale data".
- **Intentions.** A committed plan instance from the plan library (YAML). For example, `IMPROVE_PORTFOLIO`:
  1. MDA ensure data
  2. IPA ensure profile
  3. RSK diagnose
  4. OPT generate alternatives
  5. CSP check
  6. RSK re-diagnose the alternatives
  7. OPT rank
  8. Explanation service
  9. Proposal awaiting approval
- **Deliberation.**
  - *Filter function (AG p81).* Meta-rules choose the plan and decide whether to reconsider:
    - IF data is stale for more than 20% of portfolio weight THEN adopt plan `DATA_REFRESH_FIRST`.
    - IF there is no profile THEN prepend `PROFILE_CONSULTATION`.
  - *Re-planning.* When a step fails or new facts invalidate preconditions, ORCH drops the intention and re-filters. Bounded to 2 re-plans, then it returns a `failure` with reasons.
- **Human oversight.** Human-in-the-loop for all portfolio changes; the agent recommends and the human approves (AG p10).
- **Metrics.**
  - plan success rate
  - average steps
  - re-plan frequency
  - gate blocks (count of stale-data blocks)
- **Failure handling.**
  - Timeouts per step.
  - Partial results are returned with explicit `UNAVAILABLE` sections.
  - No fabricated fill-ins.

#### MDA: Market Data Agent (model-based reflex)

Course anchor: AG p54–56.

- **PEAS.**
  - *Performance measure:*
    - data freshness compliance (percentage of displayed values in a correct state)
    - provider error rate absorbed
    - API budget adherence
  - *Environment:* providers, the market clock, and cache.
  - *Actuators:* fetch, subscribe or unsubscribe, switch provider, quarantine bars, emit freshness facts.
  - *Sensors:* responses, latencies, HTTP errors, stream heartbeats, the calendar.
- **Environment.** Partially observable (provider internals are hidden), stochastic (outages), sequential, dynamic, discrete events, single agent with external services.
- **Internal model (state).** Per provider:
  - health (EWMA latency and error rate)
  - circuit-breaker state
  - remaining rate budget

  Per instrument:
  - last bar date
  - last tick time
  - freshness state
  - validation status

  Plus the market session state.
- **Condition-action rules** (simple reflex rules over the model state; AG p51–52):
  - IF the breaker is open for P AND an alternative provider Q has the capability THEN route to Q and label the source.
  - IF the market is open AND the last tick is older than 120 s THEN set state `STALE`.
  - IF a bar fails an OHLC check THEN quarantine it and emit `data_quality_issue`.
  - IF a symbol becomes visible AND stream slots are full THEN evict the least recently viewed symbol.
- **Metrics.**
  - state-correctness tests across the market-open, closed and outage cases (EXP-09)
  - mean time to detect staleness
- **Learning.** None. The design deliberately makes MDA a reflex agent with a model.

#### IPA: Investor Profiling Agent (goal-based, backward-chaining consultation)

Course anchors: AG p62–67; KR p93–98.

- **PEAS.**
  - *Performance measure:*
    - profile established with all required facts
    - number of questions asked (fewer is better)
    - contradictions surfaced
    - user edits after completion
  - *Environment:* the user and existing profile facts.
  - *Actuators:* ask a question, explain why a question is asked, post profile facts, flag conflicts.
  - *Sensors:* user answers and edits.
- **Environment.** Partially observable (the user's true preferences), deterministic given answers, sequential, static, discrete, two-party.
- **Goal.** Prove `profile_class(I, C)` and `constraints_derived(I)`.
- **Policy.** Backward chaining over the profiling rule base (§3.4):
  - Select a rule whose consequent matches the goal.
  - Unknown antecedents become sub-goals.
  - "Askable" leaf facts become questions.
  - Questions are ordered by an information-value heuristic: ask first the fact that appears in the most remaining candidate proofs. This is like the MRV and degree heuristics.
  - **"Why?"** shows the rule chain that requires the fact (KR p21).
  - **"How?"** shows the proof tree for a conclusion.
- **Metrics.**
  - average questions versus the full questionnaire (target ≤ 70% of a fixed 20-question form)
  - consistency (same answers give the same class)
  - counterfactual-invariance tests (`docs/GOVERNANCE.md` §7)

#### RSK: Risk Agent (knowledge-based expert system)

Course anchors: KR p17–21, p82–105, p38. It also has a reflex component (AG p51).

- **PEAS.**
  - *Performance measure:*
    - precision and recall of diagnoses against curated labelled scenarios (EXP-05)
    - explanation completeness (every conclusion has evidence)
  - *Environment:* portfolio, metrics and profile facts.
  - *Actuators:* post diagnoses (`risk_finding`), severity, evidence and explanations; raise `data_quality_block`.
  - *Sensors:* facts from analytics, MDA and IPA.
- **Environment.** Fully observable within a session snapshot, deterministic, episodic per session, static, discrete facts, cooperative.
- **Policy.**
  - Forward chaining over risk rules (§3.5), with meta-rules for conflict resolution.
  - Abductive diagnosis for "why did risk change?" (§3.7).
- **Metrics.** Rule coverage, false-positive rate on the "healthy portfolio" scenario set, and trace completeness.

#### OPT: Optimization Agent (utility-based, with goal-based feasibility)

Course anchors: AG p62–73.

- **PEAS.**
  - *Performance measure:* the investor-utility improvement of the proposal over the current portfolio, subject to feasibility, plus out-of-sample stability (EXP-02).
  - *Environment:* constraints, estimates and the profile.
  - *Actuators:* run solvers (CVXPY and CSP), generate alternatives, rank, post `alternative` facts and a proposal draft.
  - *Sensors:* the blackboard (profile, constraints, current portfolio, estimates).
- **Environment.** Fully observable (model inputs), stochastic outcomes (future returns), episodic per request, static during the solve, mixed discrete and continuous.
- **Goal test.** Feasibility: all hard constraints are satisfied. The CSP stage checks this (ADR-017).
- **Utility function** (AG p68–71: "utility combines multiple preferences into a single measure"):

  $$U(w) = \mu^\top w - \tfrac{\lambda}{2}w^\top\Sigma w - \sum_k c_k\,\mathrm{viol}_k(w) - \kappa\lVert w - w_0\rVert_1 - \eta\,\mathrm{instability}(w)$$

  - λ comes from the profile (`docs/FINANCIAL_MODELS.md` §8).
  - $c_k$ are the soft-constraint costs (CSP p7).
  - κ is the turnover cost.
  - The instability penalty uses the bootstrap weight dispersion.
- **Alternatives generated:**
  - O1, O2, O3, O6, HRP
  - a CSP-discrete solution
  - "minimal change": the smallest turnover that resolves the RSK findings
- **Selection.** The highest utility, shown alongside an MCDA view so the user can apply their own weights.
- **Metrics.**
  - utility gain
  - out-of-sample Sharpe and MDD versus baselines (EXP-01, EXP-02)
  - solve time

#### MON: Monitoring Agent (learning agent, human-on-the-loop)

Course anchors: AG p75–79 and p10.

- **PEAS.**
  - *Performance measure:*
    - alert precision (the share of alerts the user rates useful or acts on)
    - recall on materially adverse events (drawdown or risk-band breach in the next 20 sessions)
    - alert fatigue (alerts per week)
  - *Environment:* saved portfolios, EOD data and user feedback.
  - *Actuators:* create alerts, open a review session through ORCH, suggest rebalancing review.
  - *Sensors:* scheduled EOD runs, user feedback (useful / not useful / acted / dismissed), subsequent outcomes.
- **Environment.** Partially observable, stochastic, sequential, dynamic, discrete schedule, single agent.
- **Components** (AG p75 and the 4-component model):

  | Component | Implementation |
  |---|---|
  | Performance element | Monitoring rules: drift > threshold; risk band breach; new RSK `high` finding; data stale > N days; policy violation after a profile change. Thresholds come from per-user policy parameters θ. |
  | Critic | Evaluates each alert against (a) explicit user feedback and (b) outcome labels computed 20 sessions later: did a material adverse event follow? The result is a reward signal $r \in \{+1, 0, -1\}$. |
  | Learning element | Bounded threshold adaptation per user and alert type: $\theta \leftarrow \mathrm{clip}(\theta + \alpha\,(\text{fatigue term} - \text{miss term}),\ \theta_{min}, \theta_{max})$, where the bounds come from policy. The update is logged as a `learning_update` decision record and is reversible. The sensitivity floor cannot be lowered below policy minimums, for safety. |
  | Problem generator | Occasionally proposes exploratory reviews, such as "run the 2022 rate-shock scenario on this portfolio", when no review has happened for more than 90 days. These are suggestions only. |

- **Learning claim.** MON learns because its future alert behaviour changes as a function of evaluated feedback. That change is measured in EXP-07, which compares fixed versus adaptive thresholds on replayed history with simulated feedback policies. Storing feedback alone is **not** claimed as learning.
- **Oversight.** Human-on-the-loop (AG p10). MON may create alerts and review sessions autonomously but cannot change portfolios.

#### CPL: Copilot Agent (LLM tool-use loop)

Course anchors: AG p11 and INTRO p25. The full specification is in `docs/AI_COPILOT.md`.

- **PEAS.**
  - *Performance measure:*
    - task success
    - grounding score
    - tool-call validity
    - no unauthorised actions
    - latency and cost
  - *Environment:* the user conversation and app context.
  - *Actuators:* tool calls (read, compute, propose) and responses with structured blocks.
  - *Sensors:* user messages, workspace context, tool results.
- **Environment.** Partially observable (user intent), stochastic (LLM), sequential, dynamic, discrete.

### 2.4 Agentic decision loop mapping (AG p7)

| Loop stage | Portfolio improvement workflow | Monitoring workflow |
|---|---|---|
| Perceive | MDA fetches and validates data; IPA profile facts; portfolio frame loaded | Scheduled EOD percepts: prices, drift, metrics |
| Reason | RSK forward chaining and abduction; frames and semantic net inference | Monitoring rules over the new state |
| Plan | ORCH selects a plan by meta-rules (BDI filter) | MON decides whether to raise an alert or open a review |
| Decide | OPT utility ranking; CSP feasibility | Alert severity classification |
| Act | Proposal is created (no state change); explanation shown | Alert plus notification; optional ORCH review session |
| Monitor | After approval, MON tracks the new version | Critic labels the outcome after 20 sessions |
| Learn/Update | Decision record and feedback stored; rule-performance stats feed knowledge maintenance | Bounded threshold update (learning element) |
| Human oversight | Approval required (HITL) | Human-on-the-loop; user feedback |

---

## 3. Knowledge representation and inference (`knowledge/`)

### 3.1 KR schemes used and why

KR p39 lists four schemes: logical, procedural, network and structured.

| Scheme (KR) | Quantara use | Why this formalism fits |
|---|---|---|
| Production rules (p82–105) | Risk diagnosis, suitability, data-quality and meta-control rules | Natural, modular, explainable; "most commonly used with decision support systems" (p81) |
| Predicate/first-order logic (p57–79) | The rule condition language with variables and quantification (∀ holdings, ∃ sector); the semantics of rules | Expresses "for every asset in a portfolio…", which propositional logic cannot (p56) |
| Propositional logic and resolution (p43–56, p74–77) | Consistency checking of investor restrictions and preferences | Small finite vocabulary; resolution refutation yields an explanation of a contradiction |
| Semantic network (p106–122) | Asset taxonomy and relationships (is-a, instance-of, member-of-sector, tracks, holds, issued-by); look-through exposure | Inheritance of default properties (e.g. bond ETFs are rate-sensitive), with exceptions such as TIPS inflation-linked behaviour |
| Frames (p123–137) | Asset, Investor, Portfolio and Holding frames with slots, defaults and if-needed procedural attachments | Structured objects with defaults; procedural slots compute metrics on demand |
| Scripts (p138–144) | `RebalancingReview` and `MarketStressEvent` stereotyped event sequences | Encode procedural workflow knowledge with entry conditions, roles, props, scenes and results |
| Classes/objects (p145–149) | Pydantic domain models implementing the frames | Polymorphism and inheritance as in p81 |

### 3.2 Fact base and working memory

```python
class Fact(BaseModel):
    id: FactId
    predicate: str                  # e.g. "weight", "sector_weight", "volatility", "profile_class"
    args: tuple[Atom, ...]          # e.g. ("P1", "AAPL", 0.18)
    source: Literal["data","analytics","user","rule","agent","default"]
    derived_by: RuleFiringId | None # provenance for derived facts
    as_of: datetime; freshness: FreshnessState
    confidence: float = 1.0         # 1.0 for deterministic facts; <1 only for abductive hypotheses
```

- **Knowledge base (long-term memory).** Versioned rule sets, frames, the semantic network and scripts (KR p19).
- **Working memory (short-term memory).** Per session, facts asserted from the portfolio snapshot, analytics outputs, profile and MDA freshness (KR p19–20).
- **Fact base.** The persistent store of facts about the user and the market, from which working memory is loaded (KR p18).

### 3.3 Rule DSL

Rules are YAML in `backend/knowledge/rules/`, validated against a JSON Schema. Conditions are conjunctions of patterns with variables (`?x`), negation-as-failure (`not`), and numeric tests. They are compiled into a matcher.

```yaml
id: RSK-CONC-001
version: 1.2.0
type: declarative            # declarative | procedural | meta   (KR p84)
category: concentration
salience: 50                 # priority (KR p85)
severity: high               # used by MR-severity (KR p89)
description: Single-asset concentration above the profile limit
rationale: >
  A single non-diversified security above the investor's single-stock cap exposes the
  portfolio to idiosyncratic risk. Threshold is a Quantara policy assumption (ADR-025).
when:
  - holding(?p, ?a, ?w)
  - instrument_type(?a, EQUITY)
  - profile_limit(?p, single_stock_max, ?lim)
  - test: ?w > ?lim
then:
  assert: risk_finding(?p, concentration_single, ?a, high)
  evidence: [?w, ?lim]
  explain: "{?a} is {?w:%} of the portfolio, above the {?lim:%} single-stock limit for your profile."
tests: [tests/rules/test_rsk_conc_001.py]
```

### 3.4 Inference engine (`knowledge/engine`)

**Forward chaining (data-driven).** This is the match–select–resolve–fire cycle of KR p19 and the algorithm on p95.

```
FORWARD-CHAIN(WM, Rules, Strategy):
  fired ← ∅ ; trace ← [snapshot(WM)]
  loop
    ConflictSet ← { (r, θ) | r ∈ Rules, θ binds when(r) in WM, (r, θ) ∉ fired }   # match
    if ConflictSet = ∅ or goal_reached: break
    (r*, θ*) ← Strategy.select(ConflictSet, WM)                                    # resolve
    Δ ← apply(then(r*), θ*) ; WM ← WM ∪ Δ ; fired ← fired ∪ {(r*, θ*)}             # fire
    trace.append({conflict_set, selected: (r*,θ*), reason, derived: Δ})
  return WM, trace
```

**Backward chaining (goal-driven).** This follows KR p93, p97–98. The engine performs depth-first AND/OR search with unification-style variable binding. KR names Generalized Modus Ponens (p73) but does not teach unification, so the unification algorithm is **[Ext]**, from Russell & Norvig ch. 9. It caches proven sub-goals, detects loops, and treats askable facts as questions (used by IPA).

```
PROVE(goal, WM, depth):
  if goal ∈ WM: return proof(fact)
  if askable(goal): return ASK_USER(goal)  # records "why": the current rule chain
  for r in rules whose then matches goal (ordered by Strategy):
     θ ← unify(then(r), goal)
     if all PROVE(subst(c, θ)) for c in when(r): return proof(r, θ, subproofs)
  return fail(reason)
```

**Conflict resolution strategies.** These are pluggable, and the order is configurable per rule set. The Inspector shows why the winning rule won.

| Strategy | Source |
|---|---|
| Salience / priority | KR p85 ("choose the rule with higher priority") |
| Specificity (more conditions) | KR p85 ("prefer the one with more specific symptoms") |
| Severity | KR p89, MR1 ("choose the one with the highest severity") |
| Recency (most recently asserted facts) | [Ext] (OPS5 / LEX; Russell & Norvig) |
| Refractoriness (a rule fires at most once per binding) | [Ext] (OPS5) |

**Meta-rules** (KR p84–85: "a rule about other rules"). These are stored in `rules/meta/`:

- **MR-DQ-01.** IF any holding with weight > 5% has freshness ∈ {STALE, UNAVAILABLE} THEN suppress rules in categories {correlation, volatility_mismatch} for that holding and assert `conclusion_limited(reason)`. This is meta-reasoning about whether conclusions are justified.
- **MR-STRAT-01.** IF the goal is diagnostic (a "why" question) THEN use backward chaining or abduction ELSE use forward chaining. This selects the reasoning direction (KR p85).
- **MR-SEV-01.** IF multiple findings conflict for the same asset THEN keep the highest severity and record the rest as `superseded` (KR p89).
- **MR-UNCERT-01.** IF a diagnosis depends on an estimate with a warning flag (short history) THEN downgrade confidence and recommend additional data (KR p89 MR2 analogue: "recommend additional tests").

**Explanation facility** (KR p21):

- **"How was this concluded?"** shows the proof tree or firing chain, with facts linked to provenance.
- **"Why is this needed?"** shows, for IPA questions, the rule and goal that require the fact.
- **"Why not?"** is a counterfactual. For a named conclusion that did not fire, the engine reports the first failing condition and the value needed. For example: "Concentration rule did not fire because AAPL weight 9.0% ≤ limit 10.0%".

**Trace schema.** This is stored in `inference_trace` and rendered in the Inspector.

```json
{ "trace_id": "...", "session_id": "...", "engine": "forward|backward|abductive",
  "rulebase_version": "2026.12.0", "strategy": ["salience","specificity","severity","recency"],
  "initial_facts": [...], "cycles": [
     {"n": 1, "conflict_set": [{"rule":"RSK-CONC-001","bindings":{"?a":"NVDA"}}, ...],
      "selected": {"rule":"RSK-CONC-001","reason":"salience 50 > 30"},
      "derived": [{"fact": "risk_finding(P1,concentration_single,NVDA,high)", "evidence": [0.22,0.15]}],
      "suppressed": []}],
  "conclusions": [...], "conflicts": [...], "duration_ms": 12 }
```

### 3.5 Rule catalogue (initial set; each rule has a rationale, thresholds in policy YAML, and tests)

| Category | Example rules (IDs) | Notes |
|---|---|---|
| Concentration | RSK-CONC-001 single stock > class limit; RSK-CONC-002 single ETF > 60% unless broad-market; RSK-CONC-003 sector > cap via look-through (semantic net); RSK-CONC-004 effective N < 5 | The broad-market exception uses semantic-net inheritance: `is_a(BroadMarketETF)` |
| Correlation | RSK-CORR-001 pair ρ > 0.85 with both weights > 10%; RSK-CORR-002 an HRP cluster holding > 50% weight | Facts come from analytics and HRP clustering |
| Diversification | RSK-DIV-001 diversification ratio < 1.15; RSK-DIV-002 a single asset class > class cap | |
| Profile mismatch | RSK-FIT-001 ex-ante vol above the class band; RSK-FIT-002 crypto > class max; RSK-FIT-003 cash < liquidity need | Uses IPA facts |
| Constraint violations | RSK-POL-001 holding of an excluded asset; RSK-POL-002 a locked holding changed by a proposal | |
| Data quality | RSK-DQ-001 history < 252 sessions; RSK-DQ-002 stale price; RSK-DQ-003 quarantined bars in window; RSK-DQ-004 a mean-descriptive output uses a `split_only` (price-return) series for a held asset, or a return-sensitive optimisation was refused for a mixed basis (ADR-030, ADR-031) | Pair with MR-DQ-01. RSK-DQ-004 recommends a total-return upgrade. |
| Asset-class exposure | RSK-AC-001 fixed income concentrated in long duration (> 70% of bonds with duration > 10); RSK-AC-002 equity > class max | Duration comes from frame slots |
| Conflicting objectives | IPA-CONF-001 target return requires vol above the capacity band; IPA-CONF-002 high tolerance but horizon < 2 years and high liquidity need | Also checked via propositional resolution (§3.8) |
| Not "safe by asset class" | RSK-SAFE-001: a bond holding with high duration still triggers rate-risk findings | Enforces the brief's rule against labelling assets safe by class |
| Profiling | IPA-* backward-chaining rules for tolerance and capacity classes and their min combination | KR p93 goal-driven |
| Monitoring | MON-DRIFT-001, MON-BAND-001, MON-NEWRISK-001, MON-DQ-001 | Thresholds θ are learned within bounds |

### 3.6 Frames (`knowledge/frames`)

Frames follow KR p123–136: slots, values, defaults, procedural attachments, and inheritance via `a_kind_of`/`instance_of`.

```yaml
frame: BondETF
a_kind_of: ETF
slots:
  asset_class: {default: fixed_income}
  rate_sensitive: {default: true}
  effective_duration: {if_needed: reference_data.duration}      # procedural attachment (KR p123, p136)
  volatility_1y: {if_needed: analytics.volatility(window=252)}   # computed on demand, cached with as_of
---
frame: TIP          # instance
instance_of: BondETF
slots: {inflation_linked: true, tracks: "US TIPS index"}
```

The three inference techniques of KR p136 are implemented:

1. Explicit slot value.
2. Inheritance up `a_kind_of`/`instance_of`.
3. Executing the procedural slot.

The Inspector shows which technique produced each slot value.

### 3.7 Semantic network and abduction

- **Graph.** Nodes are instruments, classes (Equity, LargeCap, BondETF, SectorETF, CryptoAsset, …), sectors, indices and issuers. Labelled arcs: `is_a`, `instance_of`, `member_of_sector`, `tracks`, `holds(weight)` for ETF look-through, `issued_by`, `exception_of`.
- **Inference.** Inheritance with exception links, giving non-monotonic overrides (KR p119). Matching for queries such as "what is X?" (KR p121). Path queries for look-through exposure. For example, `exposure(P1, Technology)` sums direct holdings in the Technology sector and the ETF `holds` paths.
- **Limitations handled** (KR p122):
  - Multiple-inheritance conflicts are resolved by an explicit priority and reported.
  - Negation, disjunction and quantification are delegated to rules.
- **Abductive reasoning** (KR p38, "most likely explanation"). This answers "Why did portfolio volatility rise from 11% to 15%?"
  - Cause→effect rules (e.g. `correlation_increase(cluster) → vol_increase`, `weight_drift(high_vol_asset) → vol_increase`, `vol_regime_shift(asset) → vol_increase`) are run in reverse.
  - Hypotheses are scored by their quantitative contribution, using a risk-contribution decomposition of Δσ into weight-change, volatility-change and correlation-change components (a deterministic attribution).
  - Hypotheses are ranked and presented with evidence.
  - Confidence is the explained fraction of Δσ. This is not a probability claim.

### 3.8 Propositional consistency check (resolution refutation)

Investor restrictions and preferences are compiled into propositional clauses. Examples:

- `no_crypto`
- `min_crypto_5 → hold_crypto`
- `no_crypto → ¬hold_crypto`
- `income_focus ∧ max_equity_20`

To check consistency, the engine converts the clauses to CNF (KR p75) and runs resolution (KR p74–76). Deriving the empty clause signals a contradiction. The resolution proof is shown as the explanation, e.g. "You asked for at least 5% crypto and no crypto".

This is small, fast and directly lecture-traceable. Numeric restrictions are discretised into propositions by the rule compiler.

### 3.9 Scripts (KR p138–144)

```yaml
script: RebalancingReview
track: drift_triggered          # alternatives: profile_changed, scheduled, stress_event
entry_conditions: [alert(MON-DRIFT-001) OR user_request(review)]
roles: [Investor, ORCH, RSK, OPT, MON]
props: [Portfolio(current), Proposal, DecisionRecord]
scenes:
  1: {name: Assess,   actions: [MDA.ensure_fresh, RSK.diagnose]}
  2: {name: Generate, actions: [OPT.alternatives(minimal_change, utility)]}
  3: {name: Explain,  actions: [Explanation.compose]}
  4: {name: Decide,   actions: [Investor.approve_or_reject]}
  5: {name: Record,   actions: [Governance.record, MON.track]}
results: [portfolio_version_created OR proposal_rejected_with_reason, decision_record_written]
```

- The script engine instantiates scenes, binds roles, tracks progress and predicts expected next events (KR p144: "Ability to predict events").
- ORCH uses scripts as the plan templates of its plan library.
- `MarketStressEvent` is triggered when SPY falls more than 7% in 5 sessions, as a policy assumption. Its scenes are:
  1. Detect.
  2. Run the stress scenario on all saved portfolios.
  3. Notify.
  4. Offer review.

### 3.10 Reasoning types in Quantara (KR p36–38)

| Type | Where it is used |
|---|---|
| Deductive | Forward and backward chaining over rules; frame inheritance; resolution |
| Inductive | Estimation from historical samples (covariance, clusters) and CBR generalisation. Labelled as generalisations from samples with limited validity (KR p37: faulty generalisation example) |
| Abductive | Risk-change diagnosis (§3.7) |
| Meta-reasoning | Meta-rules for strategy selection, data-quality suppression and severity resolution (KR p18, p84–85) |

### 3.11 Knowledge acquisition and updating (KR p12–16, p31–33)

The seven knowledge activities (KR p31–33) map to Quantara as follows:

| Activity | Quantara |
|---|---|
| Acquisition | Rules authored from finance literature and policy by the team as knowledge engineers (KR p14). Data mining via clustering. |
| Representation | YAML rules, frames, network and scripts |
| Storage | Git plus a DB snapshot with content hashes |
| Reasoning | The inference engine |
| Retrieval | The Knowledge Base page, the search API, and the Copilot `explain_rule` tool |
| Updating/learning | A `knowledge_engineer` edits through the UI. Each edit goes through schema validation, then rule tests, then shadow evaluation on the scenario set (EXP-05 delta), then a semver bump, then activation. Statistics from MON (rule firing usefulness) feed review. |
| Utilisation | Agents and explanations |

Every decision record pins the `rulebase_version` and `policy_version` it used.

---

## 4. Investor profiling (detail)

- **Askable facts.** Each item has a stated purpose:
  - goals
  - horizon (years)
  - liquidity needs (amount and timing)
  - income stability
  - emergency fund (months)
  - loss capacity (% of net worth the portfolio represents)
  - experience
  - drawdown reaction (scenario-based questions, e.g. "the portfolio falls 20% in 3 months; what do you do?")
  - restrictions (excluded assets or sectors, crypto, optional Shariah screen)
  - preferences
- **Not collected.**
  - Protected attributes: gender, nationality, religion, ethnicity.
  - Age is optional and is only used to suggest a horizon if horizon is not given (`docs/GOVERNANCE.md` §7).
- **Scoring.**
  - The tolerance class comes from answer scores mapped by an explicit, hand-authored **decision tree**. This is the knowledge-driven decision tree of KR p86–87, shown as rules with conditions. It is not machine-learned, because no labelled data exists.
  - The capacity class comes from hard rules. For example, horizon < 2 years → capacity ≤ 2; liquidity need > 30% within 1 year → capacity ≤ 2.
- **Result.**
  - Class = min(tolerance class, capacity class).
  - The conflict is explained when tolerance > capacity.
  - The user can edit any answer. Re-derivation is incremental and every change is versioned.

---

## 5. Constraint Satisfaction subsystem (`csp/`)

### 5.1 Formal model (CSP p4–5)

A discrete allocation CSP is the triple ⟨X, D, C⟩:

- **Variables.** $X = \{x_1..x_n\}$, with $x_i$ the weight of candidate asset *i* in grid units. The default grid is $g$ = 5%, so 20 units = 100%; 2.5% is an option. Size is capped at n ≤ 25.
- **Domains.**
  - $D_i = \{0\} \cup \{\lceil l_i/g\rceil, …, \lfloor u_i/g\rfloor\}$ when a minimum position $m_i$ applies, with $l_i = \max(l_i, m_i)$. This is semi-continuous.
  - Locked holdings have singleton domains.
  - Excluded assets have domain {0}. Node consistency removes them (CSP p60).
- **Hard constraints.**

  | Constraint | Form | Arity |
  |---|---|---|
  | Budget | $\sum_i x_i = 1/g$ | n-ary linear |
  | Group caps and floors | $\sum_{i\in G} x_i \le U_G$ (and ≥ $L_G$) | n-ary |
  | Cardinality | $K_{min} \le \lvert\{i: x_i>0\}\rvert \le K_{max}$ | n-ary |
  | Pairwise, user-defined | e.g. "not both TLT and IEF above 20%" | binary |

- **Soft constraints** (CSP p7: "represented by a cost for each variable assignment"):
  - preference for chosen assets or sectors
  - distance from the current portfolio (turnover)
  - deviation from the target vol band, using an incremental quadratic evaluation
  - Total cost is $\sum_k c_k\,\mathrm{viol}_k$.
- **Terminology** (CSP p5).
  - A *partial assignment* is a prefix of assigned weights.
  - A *complete assignment* has all $x_i$ assigned.
  - It is *consistent* when no constraint is violated.
  - A *solution* is a complete and consistent assignment.
  - The *optimisation variant* minimises the soft cost (CSP p5: "maximize an objective function").

### 5.2 Algorithms (all instrumented)

| ID | Algorithm | Course anchor | Notes |
|---|---|---|---|
| A0 | Generate-and-test (tiny n only, for teaching) | CSP p8, p29 | Shows the N!·Dᴺ versus Dᴺ point (p29, p37) |
| A1 | Chronological backtracking (CSP-BACKTRACKING) | CSP p46–48 | Static variable order, ascending values |
| A2 | A1 + MRV (+ degree tie-break) | CSP p50–51 | |
| A3 | A2 + LCV | CSP p52 | LCV estimates remaining budget flexibility for neighbours |
| A4 | A1 + forward checking | CSP p53–57 | For n-ary sum and cap constraints, FC uses bounds reasoning: remaining min and max reachable sums must bracket the residual. This is the n-ary generalisation; the slides show binary FC. |
| A5 | A4 + MRV + LCV | CSP p49–54 | |
| A6 | Maintaining arc consistency (AC-3 on binary constraints + bounds consistency on linear n-ary) | Concept and trace: CSP p78–84. AC-3 pseudocode and complexity: [Ext] Russell & Norvig §6.2. GAC/bounds: [Ext] | Node consistency preprocessing (p60) |
| A7 | Min-conflicts local search (with random restarts) | CSP p85–87 | Incomplete: cannot prove infeasibility; used for large or tight instances and as the soft-cost improver |
| A8 | Branch-and-bound on soft cost over A5/A6 | CSP p5 (objective); [Ext] | Returns the best solution found plus a proven-optimal flag, if the search completes within the budget |

- **Counters.** Every algorithm records:
  - nodes expanded
  - consistency checks
  - backtracks
  - domain values pruned (FC, AC)
  - max depth
  - time
  - solutions found
- **Search-tree trace.** Optional, capped at 5,000 nodes for UI rendering.
- **Budgets.** Node limits and time limits produce a `BUDGET_EXHAUSTED` status. This is never reported as "infeasible".

### 5.3 Cooperation with continuous optimisation (ADR-017)

```
Candidates (≤25) ─► CSP: feasibility + structure (support set S, discrete weights x*) ─┐
                                                                                        ├─► CVXPY on S with same hard constraints
User constraints ─► node consistency + infeasibility check ─────────────────────────────┘     (continuous weights w*)
                                                                                         └─► RSK re-diagnosis ─► OPT ranking
```

- **Stage A** guarantees that the discrete structure is feasible. It can also return the k best supports by soft cost.
- **Stage B** solves O1–O5 restricted to $S$, with bounds that enforce minimum positions for held assets. The grid points are a subset of the continuous feasible region under identical constraints, so a Stage-A solution is always a feasible point for Stage B. The converse does not hold (see the feasibility semantics below).
- **Claims are stated precisely.** Stage A is complete for feasibility of the discretised problem (A1–A6, A8), within the budget. Stage B is optimal for the continuous problem given the support. No claim of global mixed-integer optimality is made.
- **Scalability.** Screening by RSK, the user and OPT reduces ~600 instruments to ≤ 25 candidates. Exhaustive search over the S&P 500 is never attempted.

### 5.4 Infeasibility explanation and relaxation

**Feasibility semantics (review finding F-02).** Rounding bounds to the grid ($\lceil l_i/g\rceil$, $\lfloor u_i/g\rfloor$) can make the *discretised* problem infeasible while the continuous problem is feasible. Example: three assets each capped at 36% are feasible continuously and on a 5% grid (35% + 35% + 30%), but not on a 10% grid, where each is at most 30%, so the total is at most 90%. The solver therefore reports one of four statuses, and never reports "infeasible" for anything weaker than a proof about the continuous constraints:

| Status | Meaning | How it is established |
|---|---|---|
| `FEASIBLE` | A grid solution exists (and is returned) | Search finds it |
| `GRID_INFEASIBLE` | No grid solution exists, but the continuous constraints are satisfiable | Complete search (A1–A6, A8) exhausts the grid; an LP feasibility check on the continuous relaxation succeeds. The UI suggests a finer grid or skipping Stage A (continuous-only optimisation). |
| `INFEASIBLE` | The user's constraints are contradictory, whatever the grid | The LP feasibility check on the continuous relaxation fails, or a quick check below proves it. Only this status triggers conflict explanation (steps 2–3). |
| `BUDGET_EXHAUSTED` | Undecided within the node or time budget | Budget hit; A7 cannot prove infeasibility either |

Cardinality and minimum-position constraints are mixed-integer. For them, the "continuous relaxation" check keeps the support enumeration from Stage A and relaxes only the weight grid.


When there is no solution, or node consistency or bounds checks prove infeasibility early:

1. **Quick checks, giving immediate explanations:**
   - $\sum$ locked > 100%
   - $K_{min}\cdot m > 100\%$
   - $\sum_{\text{floors}} > 100\%$
   - a locked weight exceeding its group cap
   - an empty domain after node consistency
2. **Minimal conflict set.** QuickXplain (Junker 2004 **[Ext]**) over the user-level constraints finds a minimal subset that is jointly infeasible. Each consistency check is a bounded CSP or LP feasibility call.
3. **Relaxation proposals.** For each constraint in the conflict set, compute the smallest relaxation that restores feasibility. Examples: "raise the Technology cap from 20% to 25%", "reduce minimum holdings from 12 to 10". Proposals are ranked by normalised distance and by user-declared constraint priority (hard-locked items are never proposed for relaxation unless the user marks them as relaxable).
4. **Nothing changes silently.** Relaxations are presented as options. Applying one creates a new constraint version with a decision record.

### 5.5 Experiments

These are EXP-04 in `docs/EVALUATION_PLAN.md`.

- **Generated instances.** n ∈ {8, 12, 16, 20, 25}, grid ∈ {10%, 5%, 2.5%}, tightness levels (number and tightness of group caps, cardinality bounds), with feasible and infeasible mixes. Fixed seeds; 30 instances per cell.
- **Algorithms.** A1–A8.
- **Metrics.**
  - nodes
  - checks
  - backtracks
  - prunings
  - time
  - solved within budget
  - correct infeasibility detection
  - soft cost of the best solution
  - for A7, success rate and steps
- **Analysis.** Median and IQR, log-scale plots, and Wilcoxon signed-rank tests between adjacent enhancements. The slides contain no comparison methodology, so this design is our own and is disclosed as such.

---

## 6. Case-Based Reasoning: market-regime analogues (Should, P8)

- **Course status.** CBR is a course objective (INTRO p9) and on the syllabus (p10). The KR deck mentions it only (p10). Its lecture deck is pending, so the cycle used here is Aamodt & Plaza (1994) **[Ext]**.
- **Case representation.** A month-end case $c_t$ has:
  - *Problem features:*
    - trailing 63-day realised vol (SPY, TLT, GLD, BTC)
    - SPY drawdown from its 1-year high
    - SPY 6-month momentum
    - average pairwise equity correlation
    - 3m and 10y yields and their 6-month change
    - the stock–bond correlation sign
  - *Solution and outcome:* the next 3- and 6-month returns of asset classes and the reference portfolios.
- **The 4R cycle.**
  - **Retrieve.** Weighted kNN (k = 5) on standardised features (z-scores computed with point-in-time means and standard deviations).
  - **Reuse.** Show the distribution of subsequent outcomes across analogues and apply it to the user's portfolio exposures, labelled "historical analogues, not a forecast".
  - **Revise.** Analysts can adjust feature weights or mark analogues as irrelevant. Revisions are logged.
  - **Retain.** Each new month-end becomes a case, together with user annotations.
- **Evaluation.** Leave-one-out retrieval quality: do analogues' realised outcomes correlate with the actual outcome better than random cases? Reported honestly even if the result is weak.

## 7. Machine learning for knowledge extraction (ADR-026)

- **Hierarchical clustering** of correlation distances drives HRP (O8) and asserts `cluster(?a, ?k)` facts that are used by RSK-CORR-002. This is unsupervised learning producing symbolic knowledge, an example of the hybrid symbolic–statistical bridge from INTRO p22.
- **kNN retrieval** is used for CBR.
- **Ledoit–Wolf shrinkage** is used for statistical estimation.
- **Not used:** price prediction, and supervised models without labelled data.
- **Reinforcement learning** (AG p85–92) is **not** used for allocation, because of the risk of overfitting and the lack of a safe environment. The MON learning element uses a reward-like critic signal (AG p88–91 concepts) with bounded updates. This is disclosed as "RL-inspired, not an RL algorithm".

## 8. Analytics taxonomy

This taxonomy aligns with the team-3 course topic list (INTRO p32, topic 3).

| Type | Quantara |
|---|---|
| Descriptive | Metrics, exposures, charts, data quality |
| Diagnostic | RSK findings, abductive risk-change attribution, "why not" explanations |
| Predictive (estimates) | Covariance and return estimates with uncertainty, scenario impacts, CBR analogues. Never price forecasts. |
| Prescriptive | OPT alternatives, CSP-feasible structures, relaxation proposals. Always requires human approval. |
