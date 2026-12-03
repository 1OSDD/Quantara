# Course Traceability Matrix: ICS 487 to Quantara

This matrix maps course requirements and concepts to Quantara components, demonstrations, validation, and acceptance criteria. Every source reference names an actual file in `references/` and its PDF page index (or slide number). Concepts without lecture coverage are marked **External**, with citations in `docs/REFERENCES.md`. No slide references are invented.

**Status:** the matrix below was written in Phase 01. What is actually implemented, with code paths and tests, is listed in §9a; anything not in §9a is still planned.

## 0. Legend

### Source abbreviations (all in `references/`)

| Abbr. | File |
|---|---|
| PI | `ICS 487-261-Course Projects and Topics Presentation Instructions (1).pdf` (4 pp.) |
| PP | `Portfolio_Optimizer_Proposal (4).pptx` (12 slides; "s" = slide) |
| INTRO | `Week 1-ICS 487-Course Introduction (1).pdf` (37 pp.) |
| AG | `Week 4-6 ICS 487-Intelligent Agents.pdf` (101 pp.) |
| KR | `Weeks 8-11-ICS 487-Knowledge Representation Methods.pdf` (168 pp.) |
| CSP | `Weeks 12-13-ICS 487-Constraint Satisfaction Problem.pdf` (89 pp.) |

### Class

| Code | Meaning |
|---|---|
| **M** | Mandatory project requirement (PI, or INTRO grading/report pages) |
| **L** | Concept taught in the supplied lectures |
| **E** | Course syllabus concept without a supplied deck, or an extension beyond the slides (externally supported) |
| **O** | Optional product enhancement |

### Priority

MoSCoW. The roadmap phase is given in brackets.

### Extraction method

The PDFs were read page by page with PyMuPDF text extraction, because poppler was not available. Diagram labels were captured, but raster-only images were not; see §9 for the affected pages. All page numbers are PDF page indices. Printed slide numbers differ on a few pages, as noted.

---

## 1. Mandatory project requirements

| ID | Requirement | Source | Quantara implementation / component | Demonstration | Validation | Priority | Acceptance |
|---|---|---|---|---|---|---|---|
| C-M01 | Proposing and understanding the decision problem; problem and domain analysis; literature and existing solutions (9 marks) | PI p3; INTRO p16 | Report §1–3 (`docs/ACADEMIC_DELIVERABLES.md`); PRODUCT_SPEC §1–2; existing solutions (Markowitz, CML, robo-advisors) from PP s7, s9 | Presentation opening; problem framing | Rubric self-check | Must [P9] | Report sections complete, with citations |
| C-M02 | Building the intelligence: data/knowledge acquisition, IDSS architecture/design, implementation (18 marks) | PI p3; INTRO p16 | L1 data platform; L3 KB with knowledge acquisition workflow (INTELLIGENCE_DESIGN §3.11); ARCHITECTURE; all engines and agents | Live demo: Inspector, Knowledge Base, Data Sources | EVALUATION_PLAN §4–5 | Must [P0–P8] | All Must FRs complete; traceability rows Implemented |
| C-M03 | Supporting the decision: decision support and explainability; implementation and demonstration (8 marks) | PI p3; INTRO p16 | Recommendations, proposals, explanation facility, Copilot, Inspector | Journeys J1–J4 | EXP-05, EXP-06; E2E | Must [P3–P6] | Every recommendation has evidence plus a trace link |
| C-M04 | Validation and communication: evaluation/results; documentation/presentation (5 marks) | PI p3; INTRO p16 | Experiments EXP-01..10; Governance "Validation results"; report and slides | Results section; Governance Center | Stored experiment artefacts | Must [P7–P9] | Results reproducible from configs |
| C-M05 | Proposal presentation contents: intro, goals, approaches/algorithms/models, tools, plan and evaluation, deliverables | PI p3; INTRO p18 | Already delivered (PP). Final presentation mirrors them | Final slides | — | Must [P9] | Final deck covers each item |
| C-M06 | Final report (Word): EN + AR title, Summary, Introduction, Objectives, Proposed Approaches, Design and Implementation/Simulation, Analysis/Discussion, References | PI p4; INTRO p19 | `docs/ACADEMIC_DELIVERABLES.md` §2 outline | Report | Checklist | Must [P9] | All sections present |
| C-M07 | Original, editable figures and diagrams | PI p4 | Mermaid sources in docs (ADR-022); experiment figures generated from code (SVG) | Report figures | Figures regenerate from source | Must [P9] | Every figure has a source file |
| C-M08 | Descriptions of approaches/algorithms, tools, experiments and results; code and data files used | PI p4; INTRO p19 | INTELLIGENCE_DESIGN, FINANCIAL_MODELS, EVALUATION_PLAN; repo and `experiments/` | Appendix | — | Must [P9] | Submission package checklist |
| C-M09 | PowerPoint reflecting the report | PI p4 | ACADEMIC_DELIVERABLES §3 | Final presentation | — | Must [P9] | Deck aligned with the report |
| C-M10 | Similarity ≤ 10% overall, outside core sections | PI p4 | Original writing; quotes cited; similarity check before submission | — | Similarity report | Must [P9] | ≤ 10% |
| C-M11 | Grading emphasis: "what the team has learned, discovered, and implemented, not the amount of text" | PI p3 | Prioritise working, demonstrable intelligence over document volume | Live demo first | — | Must | — |
| C-M12 | Topic presentation: Ethics, Governance & Responsible AI (team assignment) | PI p1, p3 | Governance layer gives real examples (GOVERNANCE.md); Governance Center demo | Topic presentation examples | — | Must (delivered separately) | Examples drawn from the real system |

## 2. Course objectives and learning outcomes (INTRO p9)

| ID | Objective / CLO | Source | Quantara coverage | Class | Priority |
|---|---|---|---|---|---|
| C-O01 | Foundations of AI, intelligent agents, IDSS architecture, software tools, applications | INTRO p9 | Agents (§4 below), layered architecture (ARCHITECTURE §2), tool stack (DECISIONS) | L | Must |
| C-O02 | Concepts of case-based reasoning, decision trees, knowledge representation | INTRO p9 | CBR regime analogues (C-X01); hand-authored suitability decision tree (C-K20); KR (§5) | L / E | Must (KR, decision tree), Should (CBR) |
| C-O03 | Apply AI and statistical models to retrieve similar cases through the CBR cycle | INTRO p9 | CBR 4R with kNN retrieval (INTELLIGENCE_DESIGN §6) | E | Should [P8] |
| C-O04 | Analyse, design, implement, validate and understand IDSSs | INTRO p9 | Whole lifecycle: docs, then implementation, then EVALUATION_PLAN | L | Must |
| C-O05 | CLO: recognise IDSS structure, elements and techniques | INTRO p9 | Inspector "Explain this view" panels link each UI panel to its course concept | L | Must |
| C-O06 | CLO: design an IDSS for a given domain | INTRO p9 | Quantara design | L | Must |
| C-O07 | CLO: differentiate KR formalisms by domain | INTRO p9 | INTELLIGENCE_DESIGN §3.1, a table justifying each formalism | L | Must |
| C-O08 | CLO: lead teams conducting IDSS projects | INTRO p9 | Parallel tracks, roles (AGENTS.md), KB release review | L | — |

## 3. IDSS foundations

| ID | Concept | Source | Meaning per material | Quantara implementation | Component | Demo | Validation | Class | Priority | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| C-F01 | IDSS supports, not replaces, humans | INTRO p21, p24; PP s8 | "used to improve decision-making capabilities, not to substitute humans"; human–AI collaboration | No execution; HITL approval for every change | L5/L6 | Approval flow | Spy test: no change without approval | L | Must [P5] | FR-CPL-04, GOVERNANCE §3 |
| C-F02 | IDSS combines rule-based, probabilistic reasoning and data; bridges symbolic and statistical AI | INTRO p22 | "How does IDSS combine rule-based, probabilistic reasoning, and data?" | Hybrid: rules + statistics + optimisation + agents; clustering → symbolic facts | L2/L3 | Inspector shows facts derived from statistics | EXP-05 hybrid vs rules | L | Must | — |
| C-F03 | LLM embedded inside an IDSS: LLM layer → decision analytics (optimisation, simulation, utility, risk, constraints) → human | INTRO p25 | The LLM interprets and explains; analytics evaluate the candidates | CPL boundary (AI_COPILOT §1); all numbers come from engines | CPL | Copilot with tool chips | EXP-06, EXP-08 grounding | L | Must [P6] | Grounding gate |
| C-F04 | Rule-based diagnostic IDSS with inference engine and explanation facility | INTRO p30 | IF–THEN KB; inference engine matches answers; "explain why it reached its conclusion" | RSK rules, engine and explanation facility | L3 | "Why?" on findings | Rule tests | L | Must [P3] | FR-RSK-09 |
| C-F05 | ML prediction integrated with business information to support a decision | INTRO p31 | The prediction is combined with costs and constraints, then options are presented | Estimates (not price forecasts, ADR-026) combined with constraints and profile, then alternatives | L2/L4 | Optimize tab | EXP-01..03 | L | Must | — |
| C-F06 | Decision types (routine, strategic, programmed, research-based) | INTRO p21 | — | Report framing: portfolio construction is strategic and research-based; monitoring is programmed | Report | — | — | L | Could | — |
| C-F07 | Software tools for IDSS (Python, Pandas, NumPy, scikit-learn, PostgreSQL, OR-Tools, Streamlit) | INTRO p34–35 | Typical IDSS stack | Adopts Python, Pandas, NumPy, scikit-learn, PostgreSQL. Replaces Streamlit (ADR-003) and OR-Tools (ADR-007), with justification | Stack | — | — | L | Must | DECISIONS |
| C-F08 | Data-, model-, knowledge- and hybrid-driven IDSS | KR p4–10 | Definitions of each type | All four combined (INTELLIGENCE_DESIGN §1) | All | Architecture slide | — | L | Must | — |
| C-F09 | IDSS core layers: data management, model management, knowledge-based, user interface | KR p3 | Layer responsibilities | L1, L2, L3, L8 | ARCHITECTURE §2 | Diagram | Import-linter boundaries | L | Must [P0] | — |
| C-F10 | Agentic IDSS layers: data, model, knowledge, decision, action, governance | AG p8 | Where agentic AI fits in the IDSS | L1–L6 plus L7 agents | ARCHITECTURE §2 | Diagram | — | L | Must [P0] | — |
| C-F11 | Data warehouse pipeline (collect, process, store, analyse, consume); subject-oriented, integrated, time-variant, nonvolatile | KR p6–8 | Data-driven IDSS | Ingestion → validation → immutable daily bars and snapshots → analytics | L1 | Data Sources page | DQ tests | L | Must [P1] | FR-DAT-02 |
| C-F12 | IDSS development team (domain expert, knowledge engineer, programmer, project manager, end-user) | KR p12–16 | Roles; knowledge engineer interviews the expert and tests and revises the KB | `knowledge_engineer` role, KB release workflow, team roles in the report | L6 | KB release | Release tests | L | Should [P5] | FR-KB-04 |
| C-F13 | Traditional DSS vs agentic IDSS; closed-loop decision support | AG p4 | "from recommendation-centric systems to closed-loop decision support" | MON closes the loop: monitor, alert, review, proposal, feedback | MON | J3 | EXP-07 | L | Must [P8] | FR-MON-* |

## 4. Intelligent agents (AG)

| ID | Concept | Source | Meaning per material | Quantara implementation | Component | Demo | Validation | Class | Priority | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| C-A01 | Agentic decision loop: Perceive → Reason → Plan → Decide → Act → Monitor → Learn/Update + human oversight | AG p7 (also p3) | Seven-stage loop | Mapped per workflow (INTELLIGENCE_DESIGN §2.4) | ORCH, MON | Inspector timeline labelled by stage | Agent tests | L | Must [P5] | FR-INS-01 |
| C-A02 | Agent, percepts, percept sequence, agent function vs program; Agent = Architecture + Program | AG p14, p42 | f: P* → A | `Agent` protocol; per-agent function documented | agents/base | Agent catalogue | — | L | Must [P5] | FR-INS-09 |
| C-A03 | Rational agent; performance measure; rationality depends on four factors | AG p23–25 | Maximise the expected performance measure given percepts and knowledge | Explicit performance measures per agent, with metrics shown | agents | Agent catalogue metrics | Agent metrics logged | L | Must | — |
| C-A04 | Autonomy; information gathering; learning | AG p24, p26 | Behaviour determined by percepts and experience | MON learning; IPA information gathering (asks only needed questions) | MON, IPA | — | EXP-05b, EXP-07 | L | Must | — |
| C-A05 | PEAS | AG p27–33 | Performance, Environment, Actuators, Sensors | PEAS for all 7 agents | INTELLIGENCE_DESIGN §2.3 | Agent catalogue | Review | L | Must [P5] | — |
| C-A06 | Environment types (observable, deterministic/stochastic/strategic, episodic/sequential, static/dynamic/semi-dynamic, discrete/continuous, single/multi-agent; cooperative/competitive) | AG p34–40 | Classification table (p40) | Market environment and each agent classified | INTELLIGENCE_DESIGN §2.3 | Agent catalogue | — | L | Must | — |
| C-A07 | Table-driven agent | AG p44–50 | Percept-sequence lookup table; impractical at scale | Not used as an architecture. Discussed in the report as rejected (table explosion) | Report | — | — | L | Could | Report mention |
| C-A08 | Simple reflex agent (SIMPLE-REFLEX-AGENT; condition-action rules) | AG p51–53 | Acts on the current percept via rules | MDA condition-action rules; MON performance-element rules | MDA, MON | Data Sources state changes | EXP-09 | L | Must [P1] | — |
| C-A09 | Model-based reflex agent | AG p54–56 | Keeps internal state about how the world evolves | MDA provider-health, freshness and market-clock model | MDA | Provider outage demo | EXP-09 | L | Must [P1] | — |
| C-A10 | Deliberative agent (plan before acting) | AG p57–59 | Symbolic model, goals, planning | ORCH plan library and deliberation | ORCH | Session timeline | Plan tests | L | Must [P5] | — |
| C-A11 | Goal-based agent (goal test, search/plan over actions) | AG p62–67 | Chooses actions that achieve goals | IPA (goal: proven profile); OPT feasibility goal via CSP | IPA, OPT | Consultation | IPA tests | L | Must [P3] | FR-PRO-01 |
| C-A12 | Utility-based agent; utility function; expected utility | AG p68–73 | Chooses the most desirable outcome via utility | OPT utility U(w) (INTELLIGENCE_DESIGN §2.3) | OPT | Alternatives ranked by utility | Utility tests; EXP-01 | L | Must [P4–P5] | FR-OPT-* |
| C-A13 | Learning agent: performance element, critic, learning element, problem generator | AG p75–79 | Improves through experience; four components | MON with all four components | MON | Threshold history, learning updates | EXP-07 | L | Should [P8] | FR-MON-06 |
| C-A14 | BDI agent (belief revision, options, filter, intentions, action) | AG p80–84 | Practical reasoning | ORCH beliefs, desires and intentions; meta-rule filter | ORCH | Inspector shows B/D/I panels | Plan selection tests | L | Must [P5] | — |
| C-A15 | Reinforcement learning agent (policy, reward, value, model) | AG p85–92 | Learns from rewards | **Not used for allocation** (ADR-026). MON critic uses a reward-like signal; disclosed as "RL-inspired" | MON | — | — | L | Could | Report discussion |
| C-A16 | Hybrid and layered architectures; coordinator/arbiter; horizontal vs vertical layering | AG p93–95 | Combine reactive, deliberative and learning layers | System is hybrid: reflex MDA, deliberative ORCH (arbiter), learning MON; vertical layering via ORCH | agents | Architecture diagram | — | L | Must | — |
| C-A17 | Single-agent vs multi-agent IDSS (advantages and challenges) | AG p9 | Specialisation vs coordination overhead | Per-workflow choice with justification (INTELLIGENCE_DESIGN §2.2) | ORCH, CPL | — | Report discussion | L | Must | — |
| C-A18 | Multi-agent decomposition example (data, prediction, risk, optimisation, explanation, execution, monitoring) | AG p12 | Specialised agents for a goal | Adapted: MDA, RSK, OPT, MON. Explanation is a service (ADR-008). No execution agent (governance) | agents | — | — | L | Must | — |
| C-A19 | Human-in/on/out-of-the-loop; autonomy earned through evidence | AG p10 | Autonomy levels by risk and reversibility | Autonomy matrix (GOVERNANCE §3) | L6 | Governance Center matrix | Spy tests | L | Must [P5] | — |
| C-A20 | LLMs useful but not enough; agent = control loop around models and tools | AG p11 | The LLM is a reasoning/interface component | CPL loop with tools; LLM-off mode | CPL | Copilot | EXP-08 | L | Must [P6] | FR-GLB-04 |
| C-A21 | Agent risks: hallucination, goal misalignment, stale data, automation bias, excessive tool permissions, privacy, traceability, cascading errors | AG p98 | Risks list | Grounding verifier; DQ gates; no write tools; evidence chips; session pins; traces | CPL, MDA, L6 | Governance demo | EXP-06, 08, 09 | L | Must | Copilot gates |
| C-A22 | Agent properties: autonomous, reactive, proactive, social | AG p5 | — | MON proactive alerts; MDA reactive; message passing (social) | agents | — | — | L | Must | — |
| C-A23 | Support vs autonomy boundary (final discussion) | AG p99 | Where to draw the line | Report discussion, backed by the autonomy matrix | Report | — | — | L | Should | — |
| C-A24 | Agent communication (typed messages / performatives) | AG p5 ("social"), p9 (communication errors); detailed ACLs not in the deck | — | Typed messages inspired by FIPA-ACL | Blackboard | Message log | Tests | E | Must | — |

## 5. Knowledge representation and reasoning (KR)

| ID | Concept | Source | Meaning per material | Quantara implementation | Component | Demo | Validation | Class | Priority | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| C-K01 | Expert system / IDSS architecture: user interface, knowledge acquisition, fact base, knowledge base, inference engine, meta-reasoning, explanation module | KR p17–18, p20–21 | Components of a knowledge-based IDSS | Each component exists (INTELLIGENCE_DESIGN §3) | knowledge | KB and Inspector pages | Engine tests | L | Must [P3] | — |
| C-K02 | Production system model: LTM rules (declarative, procedural, meta); STM facts; match → select → resolve → fire → repeat | KR p19–20 | Recognise-act cycle (name not used in the slides) | FORWARD-CHAIN loop with trace | knowledge/engine | Rule firing trace | KR p100–104 reproduction | L | Must [P3] | FR-INS-04 |
| C-K03 | Knowledge base vs fact base vs working memory | KR p18–21, p82 | KB = rules (LTM); facts = STM | Versioned KB; persistent fact base; per-session working memory | knowledge | WM viewer | — | L | Must | FR-INS-02 |
| C-K04 | Explanation facility: how and why | KR p21, p3 | "how a particular conclusion is reached and why a specific fact is needed" | How, why and why-not explanations | knowledge, UI | "Why?" buttons | Explanation tests | L | Must [P3] | FR-PRO-04, FR-RSK-09 |
| C-K05 | Meta-reasoning | KR p18 | Strategy selection, self-monitoring | Meta-rules MR-DQ, MR-STRAT, MR-SEV, MR-UNCERT | knowledge | Suppressed rules in the trace | Meta-rule tests | L | Must [P3] | — |
| C-K06 | Rule types: declarative, procedural, meta | KR p84 | — | DSL `type` field | knowledge | KB browser | Schema tests | L | Must | — |
| C-K07 | Conflict resolution: priority, specificity, severity, "recommend additional tests" | KR p85, p89 | Meta-rules decide among the conflict set | Salience, specificity, severity strategies; MR-UNCERT | engine | Selection reason in the trace | KR p89 reproduction | L | Must | — |
| C-K08 | Conflict resolution: recency, refractoriness | Not in KR | — | Implemented and labelled External | engine | — | Tests | E | Should | — |
| C-K09 | Forward chaining (data-driven, bottom-up) with algorithm and traces | KR p93, p95–96, p99–104 | Fire rules from facts until no rule applies or the goal is reached | RSK diagnosis | engine | Risk findings trace | Reproductions | L | Must [P3] | — |
| C-K10 | Backward chaining (goal-driven, top-down) with algorithm and trace | KR p93, p97–98 | Prove the goal through sub-goals | IPA consultation; suitability "why" queries | engine | Proof tree | KR p98 reproduction | L | Must [P3] | FR-INS-05 |
| C-K11 | Forward vs backward comparison (planning vs diagnosis, BFS-like vs DFS-like) | KR p94, p99 | When to use each | MR-STRAT selects the direction | engine | — | — | L | Must | — |
| C-K12 | Production rule examples and rule types (relation, recommendation, directive, strategy, heuristic) | KR p82–92 | — | Rule catalogue categories annotated by type | KB | — | — | L | Must | — |
| C-K13 | Production rule advantages and limitations | KR p105 | Natural and modular; many rules needed | Discussed in the report; mitigated by frames and the semantic net | Report | — | — | L | Should | — |
| C-K14 | Propositional logic: syntax, semantics, connectives, entailment, inference rules (MP, MT, syllogisms) | KR p43–55 | — | Restriction consistency (propositional encoding); MP in chaining | knowledge/resolution | Contradiction explanation | Unit tests | L | Must [P3] | FR-PRO-06 |
| C-K15 | Limits of propositional logic, which motivate FOL | KR p56 | Cannot express object properties or generalities | Rules use variables (FOL patterns) | DSL | — | — | L | Must | — |
| C-K16 | First-order logic: predicates, quantifiers, scope, common mistakes, inference rules (UI, EI, Skolem, GMP) | KR p57–73 | — | Rule conditions = conjunctive FOL patterns with implicit ∀; ∃ via pattern existence; GMP in chaining | DSL/engine | Rule YAML with predicates | Matcher tests | L | Must | — |
| C-K17 | Unification | Not taught in KR (GMP named at p73) | — | Pattern matching / unification | engine | — | Tests | E | Must | — |
| C-K18 | Resolution refutation and CNF conversion (7 steps) | KR p74–77 | Proof by contradiction | Consistency check proof shown to the user | knowledge/resolution | Contradiction proof | KR p76 reproduction | L | Must [P3] | — |
| C-K19 | Semantic networks: nodes, labelled arcs (is_a, instance, has-part), inheritance with exceptions, matching, limitations | KR p106–122 | — | Asset taxonomy and look-through exposure | knowledge/semnet | Graph explorer | Inheritance tests | L | Must [P3] | FR-KB-02 |
| C-K20 | Tree-structured rules / decision tree converted to rules | KR p86–87; INTRO p9 (decision trees) | Tree-to-rules | Hand-authored suitability decision tree compiled into IPA rules | IPA | Profile proof | Profile tests | L | Should [P3] | — |
| C-K21 | Frames: slots, values, defaults, procedural attachments, inheritance; three inference techniques | KR p123–136 | — | Asset, Investor and Portfolio frames | knowledge/frames | Frame inspector showing the technique per slot | Frame tests | L | Must [P3] | FR-KB-03 |
| C-K22 | Scripts: entry conditions, roles, props, track, scenes, results | KR p138–144 | Stereotyped event sequences | `RebalancingReview`, `MarketStressEvent` | agents/plans | Session timeline by scene | Script tests | L | Must [P5] | — |
| C-K23 | Classes and objects (OOP as KR) | KR p145–149, p81 | Restricted inference via inheritance and polymorphism | Pydantic domain models implement the frames | domain | — | — | L | Must | — |
| C-K24 | Deductive, inductive and abductive reasoning | KR p36–38 | General→specific; specific→general; best explanation | Deduction: rules. Induction: estimation, CBR. Abduction: "why did risk change?" | engine, analytics | Risk-change view | Abduction tests | L | Must (deduction), Should (abduction) | FR-RSK-10 |
| C-K25 | Representation = syntax + semantics + reasoning; good KR language criteria | KR p35, p40 | — | DSL design rationale (report) | DSL | — | Schema | L | Must | — |
| C-K26 | Declarative vs procedural knowledge | KR p41 | "what" vs "how" | Declarative rules and frames vs procedural attachments and scripts | KB | — | — | L | Must | — |
| C-K27 | DIKW hierarchy | KR p23–27 | Data → information → knowledge → wisdom | Report framing: raw bars → metrics → findings → human decision | Report | — | — | L | Could | — |
| C-K28 | Seven knowledge activities (acquisition, representation, storage, reasoning, retrieval, updating/learning, utilisation) | KR p31–33 | — | INTELLIGENCE_DESIGN §3.11 mapping | KB | KB release | Release tests | L | Must | — |
| C-K29 | Reasoning under uncertainty (multi-valued, probability/Bayes, certainty factors, fuzzy) | KR p35 (named only); KR p87 (rule confidences) | Listed, not taught | Confidence on abductive hypotheses (explained fraction); Bayesian via Black–Litterman | engine, optimisation | — | — | E | Should | — |
| C-K30 | Non-monotonic inference via exception links | KR p119 | Defaults overridden | Semantic-net exceptions, frame default overriding | semnet, frames | — | Tests | L | Must | — |
| C-K31 | Prolog / VisiRule (flowchart → Prolog code) | KR p151–167 (VisiRule); Prolog agenda only (p2, p150) | Tool for visual KBs | Not used (ADR-006). Optional Prolog-style export of rules (Could) | — | — | — | L | Could | — |

## 6. Constraint satisfaction (CSP)

| ID | Concept | Source | Meaning per material | Quantara implementation | Component | Demo | Validation | Class | Priority | Acceptance |
|---|---|---|---|---|---|---|---|---|---|---|
| C-C01 | CSP ⟨X, D, C⟩; variables, domains, constraints | CSP p4 | — | Allocation CSP (INTELLIGENCE_DESIGN §5.1) | csp | Inspector CSP model view | Model tests | L | Must [P4] | FR-CSP-01 |
| C-C02 | State; partial, complete, consistent assignment; solution; optimisation variant | CSP p5 | — | Terminology used in the UI and traces | csp | Explorer | — | L | Must | — |
| C-C03 | Discrete/continuous variables; finite/infinite domains | CSP p6 | — | Weights discretised to a grid on purpose; the continuous part is delegated to CVXPY (ADR-017) | csp, optimisation | — | — | L | Must | — |
| C-C04 | Constraint types: unary, binary, higher-order; soft constraints as costs | CSP p7 | — | Unary (locks, exclusions, bounds), binary (pairwise user rules), n-ary (budget, caps, cardinality), soft costs | csp | Constraint editor | Tests | L | Must | — |
| C-C05 | Global constraint (Alldiff) | CSP p24 | — | Analogue: n-ary budget and cardinality constraints | csp | — | — | L | Must | — |
| C-C06 | Solving phases: enumeration, propagation, test | CSP p8, p21–22 | — | Solver structure | csp | — | — | L | Must | — |
| C-C07 | Constraint graph | CSP p28 | Nodes = variables, arcs = constraints | Constraint (hyper)graph visualisation | UI | CSP model view | — | L | Should | — |
| C-C08 | CSP as standard search; N!·Dᴺ vs Dᴺ; commutativity | CSP p29–30, p37, p46 | — | A0 vs A1 on tiny n; complexity discussion | csp | Counters | EXP-04 | L | Must | — |
| C-C09 | DFS and backtracking (CSP-BACKTRACKING pseudocode) | CSP p37–48 | — | A1 | csp | Explorer | Lecture reproductions; EXP-04 | L | Must [P4] | FR-CSP-02 |
| C-C10 | MRV and degree heuristic | CSP p49–51 | Fail-first; tie-break | A2 | csp | Explorer shows the variable choice reason | EXP-04 | L | Must | — |
| C-C11 | LCV | CSP p52 | Least constraining value | A3 | csp | Value choice reason | EXP-04 | L | Must | — |
| C-C12 | Forward checking (traces: map, 4-houses, 4-queens) | CSP p53–77 | — | A4/A5 with bounds reasoning for n-ary constraints | csp | Domain reductions in the explorer | Reproductions; EXP-04 | L | Must | — |
| C-C13 | Node consistency (1-consistency) | CSP p60 | Unary constraints via domain reduction | Preprocessing | csp | — | Tests | L | Must | — |
| C-C14 | Constraint propagation; arc consistency (concept and trace) | CSP p53, p65, p78–84 | Arc X→Y consistent iff ∀x ∃y | A6 (MAC) | csp | Explorer shows the AC failure | Map-example reproduction; EXP-04 | L | Must | — |
| C-C15 | AC-3 algorithm and complexity; generalised AC / bounds consistency | Not in the CSP deck | — | A6 implementation details | csp | — | — | E | Must | — |
| C-C16 | Local search for CSPs (min-conflicts-style pseudocode) | CSP p85–87 | Incomplete; iterative repair | A7 | csp | — | EXP-04 | L | Must | — |
| C-C17 | Backjumping; tree-structured CSPs | CSP p49 (named only) | — | Not implemented (Could); discussed in the report | — | — | — | L | Could | — |
| C-C18 | Branch-and-bound for the optimisation CSP | CSP p5 (objective); algorithm External | — | A8 | csp | — | EXP-04 | E | Should | — |
| C-C19 | Infeasibility explanation (minimal conflict sets) | Not in the CSP deck | — | QuickXplain plus relaxations | csp | Infeasibility card | Minimality tests | E | Must | FR-CSP-04 |
| C-C20 | Real-world CSP applications (scheduling, assignment, resource allocation, configuration) | CSP p9–12 | — | Portfolio allocation as resource allocation under constraints (report framing) | Report | — | — | L | Must | — |

## 7. Syllabus topics without supplied decks (External; see `docs/REFERENCES.md` §3)

| ID | Concept | Syllabus source | Quantara implementation | External reference | Class | Priority |
|---|---|---|---|---|---|---|
| C-X01 | Case-based reasoning: retrieve, reuse, revise, retain | INTRO p9–10; KR p10 (mention) | Market-regime analogues (INTELLIGENCE_DESIGN §6) | Aamodt & Plaza 1994 | E | Should [P8] |
| C-X02 | Decision trees | INTRO p9 | Hand-authored suitability tree (C-K20); no learned tree (no labels) | Sharda et al.; Russell & Norvig | E/L | Should |
| C-X03 | Uncertainty and probabilistic reasoning | INTRO p10 | VaR/CVaR, bootstrap uncertainty, scenario uncertainty bands, conditional Gaussian propagation | Standard texts | E | Must |
| C-X04 | Bayesian decision analysis and value of information | INTRO p10 | Black–Litterman Bayesian posterior (Should). Value-of-information note: IPA question ordering by information contribution (heuristic, not formal VOI) | Black & Litterman 1992; Russell & Norvig ch. 16 | E | Should |
| C-X05 | ML for knowledge extraction (supervised, unsupervised, reinforcement) | INTRO p10 | Unsupervised: hierarchical clustering (HRP, cluster facts), kNN (CBR). No price-prediction ML (ADR-026) | López de Prado 2016; scikit-learn docs | E | Should |
| C-X06 | IDSS architecture (weeks 10–11) | INTRO p10 | Covered through KR p3 and AG p8 layers | Sharda et al. | E/L | Must |
| C-X07 | IDSS analysis, design and implementation | INTRO p10 | Phase 01 docs; roadmap | Sharda et al. | E | Must |
| C-X08 | Informed search | INTRO p10; AG p62 (A* named) | CSP heuristics are informed choices. No route-search problem in the domain, so no forced A* | Russell & Norvig ch. 3 | E | Could |
| C-X09 | Multi-criteria decision support | KR p10 (MCDS module, mention) | TOPSIS comparison | Hwang & Yoon 1981 | E | Should [P8] |
| C-X10 | Descriptive, diagnostic, predictive and prescriptive analytics | INTRO p32 (topic list) | INTELLIGENCE_DESIGN §8 | Sharda et al. | E | Must |
| C-X11 | Portfolio theory (Markowitz, CML, tangency, two-fund separation) | PP s2, s7, s10–11 (project proposal) | FINANCIAL_MODELS §4 | Markowitz 1952; Sharpe 1964; Tobin 1958 | E (domain) | Must |

## 8. Ethics, governance and responsible AI (team topic)

| ID | Concept | Source | Quantara implementation | Validation | Class | Priority |
|---|---|---|---|---|---|---|
| C-G01 | Can AI eliminate bias? Ethical risks of high-stakes AI; role of human judgment; accuracy vs explainability vs usability | INTRO p23 | Fairness mechanisms (GOVERNANCE §7); HITL; explanation design | Fairness tests | L | Must |
| C-G02 | Humans retain ethical judgment and goal-setting | INTRO p24 | User sets goals and approves | Spy test | L | Must |
| C-G03 | Challenges: proper autonomy, ethical decision-making, uncertainty, security and privacy | AG p6 | Autonomy matrix, privacy, security controls | GOVERNANCE tests | L | Must |
| C-G04 | Learning-agent limitations: data quality, bias, explainability, human oversight, privacy | AG p79 | DQ gates; bounded learning; oversight | EXP-07 safety floors | L | Must |
| C-G05 | Governance layer: authorisation, audit, human approval, safety controls | AG p8 | RBAC, decision records, approvals, policy gates | Governance suites | L | Must |
| C-G06 | Agent risk catalogue | AG p98 | See C-A21 | EXP-06/08/09 | L | Must |
| C-G07 | Topic: Ethics, Governance & Responsible AI for fairness, privacy and security in IDSS | PI p1 | GOVERNANCE.md; Governance Center | — | M | Must |

## 9. Rubric coverage map

| Rubric item (PI p3) | Marks | Primary evidence | Rows |
|---|---|---|---|
| Proposing and understanding the decision problem | 9 | Report §1–3; PRODUCT_SPEC; domain analysis; existing solutions | C-M01, C-F01, C-X11 |
| Building the intelligence | 18 | Data platform; KB and engine; agents; CSP; optimisation; architecture | §3–§7 rows marked Must |
| Supporting the decision | 8 | Explanations, Inspector, Copilot, proposals, demo | C-M03, C-K04, C-F03, C-A19 |
| Validation and communication | 5 | EXP-01..10; Governance validation panel; report and slides | C-M04, C-M06–C-M10 |

## 9a. Implementation evidence (updated per phase)

Only rows with running, tested code are listed. Rows not listed here are still planned (for example CBR, frames and semantic networks, Black–Litterman). Milestones M1–M10 belong to the accelerated delivery (see `STATUS.md`). Last updated 2026-11-30.

| Row | Phase | Evidence in the codebase | Test |
|---|---|---|---|
| C-F09 IDSS core layers (KR p3) | P0 | Backend modules `core`, `data`, `governance`, `api` with enforced import directions (`backend/pyproject.toml` `[tool.importlinter]`) | `lint-imports` (5 contracts kept) |
| C-F10 Agentic IDSS layers, governance layer (AG p8) | P0 | `governance` module: users, RBAC (`Access` dependency on every route), sessions, audit log, hash-chained decision records | `tests/test_routes_and_system.py`, `tests/test_auth_api.py`, `tests/test_chain.py` |
| C-G05 Governance: authorisation, audit, safety controls (AG p8) | P0 | Append-only triggers, SHA-256 chain with verification endpoint, CSRF, login throttle, the Governance page | `tests/test_chain.py` (tamper detected at seq 3; gap detection; 8-thread concurrency) |
| C-G03 Security and privacy (AG p6) | P0 | Secrets as `SecretStr`, never serialised; server-side keys only; CSP and security headers | `tests/test_contracts.py`, `tests/test_routes_and_system.py` |
| C-F01 IDSS supports, not replaces, humans; C-A19 human-in-the-loop (INTRO p21, p24; AG p10) | M2 | Every portfolio change is a `Proposal` the owner approves; approval writes an immutable version and a hash-chained record; no trade execution exists | `tests/test_portfolios.py` (nothing held until approved; stale proposal 409; chain verifies) |
| C-K01 / C-K03 Expert-system components; KB vs working memory (KR p17–21) | M3 | Versioned YAML rule bases (`backend/knowledge/rules/`) as long-term memory; per-run `WorkingMemory` of facts with provenance; traces stored in `inference_trace` | `tests/test_inference_engine.py`, `tests/test_knowledge_base.py` |
| C-K02 / C-K09 Forward chaining, match–select–fire cycle (KR p19, p93–96) | M3 | `knowledge/engine/core.py` `forward_chain`; risk diagnosis over portfolio facts (`portfolio/diagnosis.py`, rule base `risk`) | `tests/test_inference_engine.py`, `tests/test_risk_diagnosis.py` |
| C-K04 Explanation facility: how, why, why-not (KR p21) | M3 | Conclusions carry evidence and plain-language text; profiling questions carry the rule chain that needs them; `why_not` reports the first failing condition (`/api/v1/lab/why-not`) | `tests/test_inference_engine.py::test_explanations_how_and_why_not`, `tests/test_risk_diagnosis.py::test_lab_is_role_gated_and_explains` |
| C-K05 / C-K06 Meta-rules and rule types (KR p18, p84) | M3 | `MR-DQ-01`, `MR-DQ-02` (type `meta`) suppress correlation and volatility-fit findings when a material holding's price is stale; MR-SEV-01 keeps the most severe finding per subject | `tests/test_inference_engine.py`, `tests/test_risk_diagnosis.py::test_stale_prices_suppress_dependent_checks` |
| C-K07 Conflict resolution by priority, specificity, severity (KR p85, p89) | M3 | Configurable strategy; each cycle records the conflict set and why the winner won | `tests/test_inference_engine.py::test_conflict_resolution_order_and_reason` |
| C-K08 Recency and refractoriness (External: OPS5, Russell & Norvig) | M3 | Recency in the strategy; each rule fires at most once per binding | `tests/test_inference_engine.py` |
| C-K10 Backward chaining with askable facts (KR p93, p97–98) | M3 | Investor profiling proves `profile(?p)`, asking only for answers the proof needs (`portfolio/profiling.py`, rule base `profile`); the first-run onboarding (`frontend/src/routes/onboarding.tsx`, 2026-12-03) is the same consultation, one question at a time, resumable from the server | `tests/test_inference_engine.py`, `tests/test_profiling.py` |
| C-K17 Unification (External: Russell & Norvig ch. 9) | M3 | `unify` with variables on both sides, used by backward chaining | `tests/test_inference_engine.py::test_unify_both_sides` |
| C-C01–C-C04, C-C13 CSP model ⟨X, D, C⟩, terminology, constraint types, node consistency (CSP p4–7, p60) | M4 | `csp/core.py` (Unary, Binary, LinearSum, CountNonzero; soft costs per assignment); `csp/allocation.py` grid model with semi-continuous domains | `tests/test_csp.py::test_four_houses_node_consistency_matches_slide_p60`, `test_feasible_allocation_respects_every_constraint` |
| C-C08–C-C12 Generate-and-test, backtracking, MRV/degree, LCV, forward checking (CSP p8, p29, p46–57) | M4 | Algorithms A0–A5, all instrumented (nodes, checks, backtracks, pruned, depth, time) with a capped search tree; CSP Explorer page | `tests/test_csp.py` (4-houses unique solution for every algorithm; map has 18 solutions; FC detects the empty SA only after V=blue, as on p57; A4 never expands more nodes than A1 on 25 random instances) |
| C-C14 / C-C15 Arc consistency (CSP p78–84; AC-3 External) | M4 | A6: AC-3-style queue over binary arcs plus bounds consistency on n-ary sums | `tests/test_csp.py::test_forward_checking_vs_arc_consistency_on_the_map_slides` (AC fails after WA=red, Q=green: "earlier than FC", p84) |
| C-C16 Local search (CSP p85–87) | M4 | A7 min-conflicts with random restarts; never reports "no solution" | `tests/test_csp.py::test_queens` (8-queens solved; 3-queens → budget exhausted, not infeasible) |
| C-C18 Branch and bound (External) | M4 | A8 over FC + MRV with an admissible bound on soft cost; Stage A of the optimiser | `tests/test_csp.py::test_branch_and_bound_finds_the_cheapest_solution` (equals brute force) |
| C-C19 Infeasibility explanation (QuickXplain, External: Junker 2004) | M4 | FEASIBLE / GRID_INFEASIBLE / INFEASIBLE / BUDGET_EXHAUSTED decided with an exact MILP feasibility check; minimal conflict set; smallest single-constraint relaxations, never applied automatically | `tests/test_csp.py` (grid-infeasible 36% caps; conflict minimality), `tests/test_optimize_api.py::test_conflicting_limits_are_explained_not_relaxed` |
| C-F03 LLM-free decision analytics layer: optimisation, utility, risk, constraints (INTRO p25); C-A12 utility-based agent (AG p68–73) | M4 | `optimization/problems.py` O1–O5, O7, O9 (CVXPY + Clarabel), tangency, CML, two-fund split; `portfolio/optimize.py` (profile limits → constraints, Stage A CSP → Stage B, risk re-check, RECOMMENDATION record); investor "Improve" page; no change without an approved proposal | `tests/test_optimization.py` (closed-form min-variance and tangency within 1e-6, frontier monotone, CML dominates frontier, active constraints, honest infeasibility), `tests/test_optimize_api.py` |
| C-A07–C-A16 Agent architectures: model-based reflex, goal-based, utility-based, learning, BDI, hybrid (AG p54–95); C-A04 multi-agent (AG p9) | M5 | `agents/core.py` (six agent specs with PEAS and environment type, typed messages, blackboard); `agents/review.py` portfolio review where the Orchestrator commits to a plan and the Market Data, Profiling, Risk and Optimization agents post to the blackboard; Agents page in the technical area | `tests/test_agents_monitoring.py::test_review_coordinates_agents_and_never_changes_the_portfolio`, `::test_review_of_unpriced_holdings_is_blocked_honestly`, `::test_lab_agent_views_are_role_gated` |
| C-A15 Learning agent: performance element, critic, learning element (AG p75–79); C-A19 human-on-the-loop (AG p10) | M5 | `monitoring/service.py`: monitoring rules raise plain alerts; critic = investor feedback plus outcome labelling of old alerts; learning element = bounded, logged per-user threshold change; cannot change portfolios | `tests/test_agents_monitoring.py::test_monitoring_raises_plain_alerts_once_and_learns_within_bounds`, `::test_outcome_critic_labels_old_alerts`; EXP-07 in `artifacts/experiments/RESULTS.md` |
| C-F03 / INTRO p25 LLM inside the IDSS, not the IDSS; AG p11 LLM ≠ agent; AG p98 agent risks (hallucination, stale data, tool permissions, traceability) | M6, Advisor 2.0 | `copilot/tools.py` (22 typed tools: read, compute, and two `propose` tools that only create pending proposals); `copilot/evidence.py` (server-side evidence ledger per conversation: user-isolated, expiring, invalidated when a portfolio changes); `copilot/grounding.py` (claims checked for subject, metric, period, unit, sign, portfolio and date; one repair turn, then unsupported sentences removed); `copilot/blocks.py` (visuals drawn only from evidence, never from model numbers); SSE streaming with cancellation; guided mode with the LLM disabled. Full audit: `docs/ADVISOR_AUDIT.md` Part B | `tests/test_advisor.py`, `test_advisor_tools.py`, `test_advisor_grounding.py` (mocked model); live evaluation with `anthropic/claude-sonnet-4.6` in `artifacts/advisor_eval/` (15 + 7 + 4 questions, cost and latency measured; ADVISOR_AUDIT §B9) |
| C-A21 stale data and cascading errors applied to the optimiser (AG p98); suitability limits as policy (CLAUDE.md rule 7) | Advisor 2.0 | Asset-class expected-return priors with a precision-weighted Bayesian blend (External: CAPM, Sharpe 1964; normal-normal update, pending Bayesian deck); commodity cap, growth minimum, cash cap, S&P 500 look-through limits (ADR-034, ADR-035); growth reach and cash need computed exactly by LP; conflicts among optimiser-only limits explained by a deletion filter (External: Junker 2004) | `tests/test_priors_lookthrough_finance.py`, `tests/test_optimize_policy.py` (Growth regression case, D1 conflict, profile used for the re-check); EXP-11 in `artifacts/experiments/RESULTS.md` (point-in-time walk-forward: lower forecast error, Sharpe gain not significant) |
| Scenario analysis (INTRO p25 "simulation"; External: conditional multivariate normal) | M7 | `scenarios/engine.py` shock propagation E[r_o \| r_s] = Σ_os Σ_ss⁻¹ s, historical crisis replays; Scenarios page with plain presets | `tests/test_scenarios_backtest.py::test_shock_on_two_correlated_assets_matches_the_regression_slope`, `::test_replay_buy_and_hold_path_and_drawdown`, `tests/test_whatif_api.py` |
| Walk-forward backtest, look-ahead guard (External; HRP: López de Prado 2016) | M7 | `backtest/engine.py` with `PITView` that raises `LookAheadError`, costs in bps, rebalancing; O6 risk parity and O8 HRP in `optimization/problems.py` | `tests/test_scenarios_backtest.py::test_point_in_time_guard`, `::test_risk_parity_equalises_risk_contributions`, `::test_hrp_inverse_variance_for_uncorrelated_pairs`; EXP-01/03/10 in `RESULTS.md` |
| C-K01–C-K04 evaluated: rule base vs naive checker; backward chaining question economy (KR p19–21, p93–98) | M9 | `experiments/exp05.py`: EXP-05 (42 labelled synthetic portfolios; rule base P 0.89 / R 1.00 vs naive checker P 0.93 / R 0.44; hybrid optimiser resolves 89% of findings) and EXP-05b (288 exhaustive answer sets; mean 2.44 of 5 questions; 100% agreement with an independent restatement of the policy) | `artifacts/experiments/exp05_risk_cases.json`, `exp05b_profiling.json`. Labels written by the implementing agent before the run; the planned two-person label review was not done (disclosed). |
| C-C08–C-C16 evaluated: basic vs enhanced CSP (CSP p48–87) | M9 | `experiments/run_experiments.py` EXP-04: A1–A8 on generated allocation instances, Wilcoxon on nodes | `artifacts/experiments/exp04_csp.json` (A1 vs A4 p = 3.2e-11; complete algorithms never disagree) |
| C-F09 data-management layer; C-A21 stale-data risk (KR p3; AG p98) | M10 | Hourly ingestion with a start-up catch-up; Alpaca total-return batches chained onto stored history at the overlap day (ADR-032, reconciliation evidence in `artifacts/experiments/recon_alpaca_tiingo.json`); freshness states on every price; coverage diagnostics in Lab → Data Sources; S&P 500 reference data with sources (`backend/knowledge/reference/sp500.json`) | `tests/test_market_data.py::test_chain_at_overlap_preserves_every_provider_return`, `::test_alpaca_total_return_route_and_chained_update`; `tests/test_market_overview.py` (4 tests) |

## 10. Limitations of the source analysis

1. **Raster-only content not extracted.** No figure on these pages could be read:
   - INTRO p2
   - AG p77 (learning agent components diagram), p96, p97 (Smart House diagram), p82–83 (BDI scheduling table)
   - KR p11, p50 (truth table), p88, p90, p110–111, p120, p134, p147–148, p155–160, p162–166
   - CSP: many board and map images. Their labels were extracted.
2. **Uncertain table cells.** AG p41 table cells are garbled in extraction, so their values are uncertain.
3. **Errors in the slides.** These are not propagated:
   - AG p29: actuators and sensors swapped.
   - AG p33: sensors copied from p29.
   - KR p97: "Forward" used where backward chaining is meant.
   - CSP p26: the column constraint repeats the row indices.
   - CSP p56: wrong neighbour text.
   - CSP p63: "A={4}" label.
4. **Missing lecture decks.** CBR, uncertainty/Bayesian/VOI, ML, IDSS architecture and IDSS analysis/design are external until the decks are added (`docs/REFERENCES.md` §3).
5. **Proposal PPTX.** Read via its slide XML. Its images are icons, plus one illustrative frontier chart (slide 2, labelled "Illustration only").
