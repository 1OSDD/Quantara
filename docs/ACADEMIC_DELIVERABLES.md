# Academic Deliverables: Report, Presentation, Demonstration, Rubric

**Sources:**
- Project Instructions, pp. 3–4 (abbreviated PI below).
- Course Introduction, pp. 16, 18–19 (abbreviated INTRO).
- The proposal deck (abbreviated PP).

**Schedule.** PI p2 lists Team 1's final presentation and demo as Thursday 26-11-2026, which is before this plan was written (2026-11-30). The user chose to plan without a hard deadline. **Action for the team:** confirm the actual submission and demo dates with the instructor, and re-prioritise the roadmap to fit them (`docs/IMPLEMENTATION_ROADMAP.md`).

---

## 1. Deliverables checklist (PI p4; INTRO p19)

| # | Deliverable | Requirement source | Produced from | Status |
|---|---|---|---|---|
| D1 | Final report (Word), proofread and formatted | PI p4 | §2 outline; docs/*; experiment results | Planned |
| D2 | Title in English and Arabic | PI p4 | §2.1 | Draft below |
| D3 | Original and editable figures and diagrams | PI p4 | Mermaid sources (ADR-022); experiment SVGs; draw.io exports | Planned |
| D4 | Descriptions of approaches and algorithms | PI p4; INTRO p19 | INTELLIGENCE_DESIGN, FINANCIAL_MODELS | Planned |
| D5 | Descriptions of tools | PI p4; INTRO p19 | DECISIONS, ARCHITECTURE | Planned |
| D6 | Experiments and results | PI p4; INTRO p19 | EVALUATION_PLAN; `experiments/results/` | Planned |
| D7 | Code and data files used in evaluation | PI p4 | Repository; experiment configs. Data snapshots are shared privately because of licences (ADR-012) | Planned |
| D8 | PowerPoint reflecting the report | PI p4 | §3 | Planned |
| D9 | Similarity report ≤ 10% overall, outside core sections | PI p4 | §5 | Planned |
| D10 | Live demonstration | PI p2–3 | §4 | Planned |
| D11 | Signed consent form | PI p4 | Team action (paper) | Team |

## 2. Report outline (maps to the required sections in PI p4)

### 2.1 Title (draft; have it reviewed by a native Arabic speaker)
- **EN:** *Quantara: A Hybrid Agentic Intelligent Decision Support System for Investment Portfolio Construction, Risk Analysis, and Monitoring*
- **AR (draft):** *كوانتارا: نظام هجين وذكي قائم على الوكلاء لدعم قرارات بناء المحافظ الاستثمارية وتحليل مخاطرها ومتابعتها*

### 2.2 Sections

| Section (PI p4) | Content | Primary sources in repo | Rubric item |
|---|---|---|---|
| Summary | Problem, approach (hybrid IDSS), key results (actual numbers from experiments), limitations | All | All |
| 1. Introduction | Investment decision problem; investor difficulties (PP s3–6); role of IDSS (INTRO p21–25; PP s8) | PRODUCT_SPEC §1–2 | Problem (9) |
| 2. Objectives | Product and academic objectives; scope and non-goals | PRODUCT_SPEC §3, §7 | Problem (9) |
| 3. Problem and domain analysis; literature and existing solutions | Markowitz, CML and two-fund separation; robo-advisors; estimation error (DeMiguel et al.); IDSS types; agentic IDSS | FINANCIAL_MODELS; REFERENCES | Problem (9) |
| 4. Proposed approaches | Hybrid architecture; agents (PEAS, environment); KR formalisms with justification; inference; CSP; optimisation; Copilot; governance | INTELLIGENCE_DESIGN, AI_COPILOT, GOVERNANCE | Intelligence (18) |
| 5. Design and implementation | Architecture diagrams; data platform; schema; algorithms with pseudocode; tools (and rejected alternatives); UI | ARCHITECTURE, DECISIONS, UI_UX_SPEC, MARKET_DATA_RESEARCH | Intelligence (18), Decision support (8) |
| 6. Decision support and explainability | Explanation facility, Inspector, Copilot grounding, approval workflow, worked example (one full session trace) | INTELLIGENCE_DESIGN §3.4, AI_COPILOT §7 | Decision support (8) |
| 7. Evaluation and results | EXP-01..10 with actual results, including negative ones; tests summary | EVALUATION_PLAN; results | Validation (5) |
| 8. Analysis and discussion | What worked and what did not; limitations (FINANCIAL_MODELS §11); ethics and governance; support vs autonomy (AG p99) | GOVERNANCE | Validation (5) |
| 9. Conclusion and future work | Premium data, broader markets, tax, more learning | ROADMAP | — |
| References | Lecture decks plus external references | REFERENCES | — |
| Appendices | Traceability matrix; rule catalogue; PEAS tables; experiment configs; screenshots | COURSE_TRACEABILITY | All |

**Writing rules:**
- Original wording.
- Formulas and pseudocode are written by the team and cited where they derive from sources.
- Every number in the report comes from a stored experiment artefact.

### 2.3 Figures list (all original and editable)

| Fig | Content | Source |
|---|---|---|
| F1 | Layered hybrid IDSS architecture | ARCHITECTURE §2 (Mermaid) |
| F2 | Runtime topology | ARCHITECTURE §3 |
| F3 | ER diagram | ARCHITECTURE §5.1 |
| F4 | Agentic loop mapping per workflow | INTELLIGENCE_DESIGN §2.4 (to be drawn as a diagram) |
| F5 | Blackboard and message sequence for "Improve portfolio" | New Mermaid sequence (P5) |
| F6 | Production system and inference trace example | Generated from a real trace |
| F7 | Semantic network excerpt | Exported from the KB graph |
| F8 | CSP formalisation and search-tree example | Generated from a real run |
| F9 | CSP–optimiser cooperation | INTELLIGENCE_DESIGN §5.3 |
| F10 | Efficient frontier with CML | Generated from real data |
| F11–F15 | EXP-01, 03, 04, 06, 07 result plots | `experiments/results` |
| F16 | Copilot sequence with grounding | AI_COPILOT §4 |
| F17 | Governance: decision record and hash chain | GOVERNANCE §4 |
| F18 | UI screenshots (key journeys) | App |

## 3. Final presentation outline

The proposal presentation was 15 minutes (PI p3). Confirm the final-presentation duration with the instructor. The outline below targets about 20 minutes plus Q&A and scales down by trimming sections 6–7.

1. **Problem and motivation** (2 min). The investor's decision problem, and why an IDSS (INTRO p21–25).
2. **What Quantara is** (1 min). Hybrid agentic IDSS; supports, does not replace, the investor.
3. **Live demo, Part A: investor experience** (6 min). See §4.
4. **Live demo, Part B: under the hood** (5 min). Inspector, Knowledge Base, CSP, Governance.
5. **Architecture and course concepts** (2 min). Layers, agents, KR, CSP, with traceability highlights.
6. **Results** (3 min). Actual EXP-01, 04, 06 and 07 results, including limitations.
7. **Governance and responsible AI** (1 min). Links to the team topic.
8. **Conclusion and future work** (30 s).

**Q&A preparation.** Each member owns one area: data, engines, knowledge and agents, or governance and Copilot. Prepare answers for the expected questions:
- "Is this real data?"
- "What if the LLM is wrong?"
- "Why not deep learning or price prediction?"
- "How do you know the optimiser is correct?"
- "Is the learning agent really learning?"
- "What about survivorship bias?"
- "What happens with stale data?"

## 4. Demonstration script

**Rule:** investor experience first, intelligence second. Everything shown is live behaviour. Numbers are never narrated from memory; they are read off the screen.

**Preconditions:**
- The app runs locally.
- Data was ingested within the last session.
- A demo user exists with one saved portfolio, "Core Growth", deliberately concentrated, with one open alert.
- The `REPLAY` dataset is ready as a network-failure fallback; it is clearly watermarked if used.
- The Copilot is configured with a budget.

### Part A: the investor experience

1. **Home.** Show the market status pill (open or closed, truthfully), the freshness summary, portfolios, and the alert badge.
2. **Markets.** Search "NVDA", open the asset page (chart, metrics, freshness). Open "Impact on Core Growth" and show that concentration worsens and a finding appears.
3. **Profile.**
   - Briefly show the consultation for a new persona: it asks only the questions it needs.
   - Show the "Why are you asking?" button.
   - Show the result: tolerance vs capacity, final class, and "How?".
4. **Core Growth → Risk tab.** Findings: High concentration (rule evidence), profile mismatch (vol above band), correlated cluster. Show the risk contributions.
5. **Optimize.**
   - Goal: "Improve, minimal change". Constraints: Technology sector ≤ 30%, 6–10 holdings, lock one holding.
   - Run it. Show the frontier with current, alternatives, equal weight and tangency/CML (lending), and the alternatives table.
   - Tighten a constraint so the problem becomes infeasible. Show the conflict set and the relaxation options. Choose one.
6. **Proposal.** Show the diff (weights, metrics, findings resolved). Approve. A new version is created.
7. **Copilot.**
   - Ask: "Why was this change recommended, and what's the downside?"
   - Show the tool chips, the evidence blocks and the grounding markers.
   - Then ask: "Just apply 10% Bitcoin now". It responds with a proposal pending approval, or explains the profile cap, and it never applies anything.
8. **Scenario Lab.** Run the 2022 rate shock and a custom "XLK −30%". Show the contributors and the assumptions box.
9. **Monitoring.** Open the alert, then "Start review", which runs a script session and produces a proposal. Give feedback.

### Part B: the intelligence and governance

10. **Inspector**, for the approved decision:
    - The session timeline shows the agent steps by loop stage (Perceive…Learn).
    - ORCH's BDI panel shows beliefs, desires and the selected intention (plan).
    - Working memory facts with provenance.
    - The RSK rule-firing trace: the conflict set, why one rule won (salience or severity), and the derived findings.
    - The IPA proof tree (backward chaining).
11. **CSP explorer.** The search tree with MRV/LCV choices and FC/AC prunings. Compare the counters of A1 vs A5/A6 from the stored runs.
12. **Optimiser diagnostics.** Solver status, the active sector cap and its dual.
13. **Knowledge Base.**
    - A rule's YAML with its rationale and tests.
    - The semantic network: TIP inherits from BondETF but has an exception.
    - Frames, with slot inference techniques.
14. **Governance Center.**
    - The decision record for the approval, and chain verification (OK).
    - The policies and versions.
    - The data-quality panel.
    - The validation results (tests and experiments).
    - The LLM panel (model, grounding rate, injection test results).
15. **Data Sources.** Provider health, rate budgets, licence and attribution. If possible, disconnect the network to show `CACHED`/`STALE` states and the LLM-off fallback.

**Fallbacks:**
- **Network failure:** switch to `REPLAY` (watermarked) and say so explicitly.
- **LLM failure:** demonstrate the template explanations; this is a feature.
- **Pre-recorded video:** only as a last resort, and labelled as such.

## 5. Similarity and academic integrity
- Write all prose originally. Paraphrase sources and cite them.
- Quote slide definitions sparingly, with citations (lecture name and page).
- Run the similarity check before submission and keep the report (≤ 10% overall, none in core sections).
- AI-assisted drafting must follow course policy. **Team action:** confirm the instructor's policy on AI tools and disclose usage as required.

## 6. Topic presentation linkage (Ethics, Governance & Responsible AI)
The topic presentation was scheduled for 25-10-2026 (PI p1). It has therefore probably already been delivered, which the team should confirm. Either way, it links to the final presentation and Q&A, which can draw concrete examples from Quantara:
- HITL autonomy matrix
- hash-chained decision records
- privacy filter and "what was sent"
- fairness invariance tests
- grounding verifier
- data-quality gates

The presentation should use them as illustrations of general principles rather than as product promotion.
