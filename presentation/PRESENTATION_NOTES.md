# Quantara final presentation: internal notes

Internal rehearsal notes for `Quantara_Final_Presentation.pptx`. Not for projection.

- Deck: 18 main slides plus appendix A1–A12 (30 slides in total).
- Speaker notes are written into every slide.
- Slide numbers below are the numbers shown in PowerPoint. The small section label on each slide ("05 //") is one lower, because the title slide has no label.

## 1. Update checklist before presenting

Work through this list on the day before the presentation. Nothing on it is filled in with invented values.

| # | Slide | What to update | Source of truth |
|---|---|---|---|
| 1 | 5 Investor experience | Replace the three red dashed SCREENSHOT PLACEHOLDER boxes with real screenshots of the investor UI (Home, Risk view, Proposal compare). Use the rebuilt investor UI, not the P0 developer screens. | Running app |
| 2 | 8 Data and knowledge | Fill the "Status (update)" column for each provider. As of 30 Nov 2026: Alpaca crypto and FRED DGS3MO are live; Tiingo and Alpaca equity keys are pending; SEC EDGAR is planned. | `STATUS.md` |
| 3 | 14 AI Copilot | Replace the representative chat exchange with a real transcript. Replace "[value from analyze_portfolio]" with the value the tool actually returned. Remove the "Representative exchange" label once it is real. | Copilot session log |
| 4 | 16 Evaluation | Replace every "Pending: insert result" cell with the actual result, negative results included. Update the test count in "Verified so far" (now 128, from `STATUS.md`). | `experiments/`, test run |
| 5 | A9 Demo fallback | Insert six verified screenshots, captured from the demo dataset, in the same order as the demo steps. | Running app |
| 6 | A1 Team | Confirm that Jamal Alfayez is the Knowledge Engineer. If confirmed, remove "(proposed)" and the provisional sentence in the footer. | Team |
| 7 | 1 Title | Confirm the presentation date. The course schedule listed Thu 26-11-2026, which has already passed. Add the date to the title slide if the instructor expects it. | Instructor |
| 8 | All | Confirm the time limit. The proposal presentation was 15 minutes; this deck targets about 18 minutes plus Q&A (see §2 for cuts). | Instructor |
| 9 | All | Confirm the instructor's policy on AI tools and disclose usage as required (ACADEMIC_DELIVERABLES §5). | Instructor |
| 10 | 2, 11, 12 | Sara's portfolio and the frontier are illustrative and labelled so. If you switch to a real saved portfolio, update the weights, the "6 holdings / 80%" callouts and the speaker notes together. | Demo dataset |

**Illustrative values in the deck.** These are not system output and are labelled as illustrative or conceptual on the slides:
- Sara's portfolio (slide 2):
  - Weights: NVDA 22%, AAPL 18%, MSFT 18%, SPY 20%, AVGO 12%, AMD 10%.
  - 80% Information Technology from the five single stocks; SPY is not counted.
  - Effective N of about 5.6.
- The frontier and CML sketch (slide 12): a conceptual drawing, not a computed result.
- The λ values by risk class (slide 12): Quantara policy assumptions.
- The CSP toy problem (slide 13): worked by hand on a 10% grid.

## 2. Speakers and timing

Target: about 18 minutes. Hand over at the transitions written at the end of each slide's notes.

| Slides | Topic | Speaker | Time |
|---|---|---|---|
| 1–4 | Title, problem, existing tools, solution | Ziyad (Project Manager) | 3:15 |
| 5–6 | Investor experience, why an IDSS | Ziyad | 1:45 |
| 7 | Architecture | Osama (Programmer) | 1:00 |
| 8–10 | Data and knowledge, agents, knowledge representation | Jamal (Knowledge Engineer, provisional) | 3:00 |
| 11–12 | Financial risk, optimisation | Omar (Domain Expert) | 2:00 |
| 13–14 | CSP, AI copilot | Osama | 2:00 |
| 15 | Governance (team topic) | Ziyad | 1:00 |
| 16 | Evaluation | Omar | 0:45 |
| 17 | Live demo | Osama drives, Omar narrates | 4:00 |
| 18 | Conclusion | Ziyad | 0:45 |

If the time limit is 15 minutes:
- Shorten the demo to steps 1, 4, 5, 6, 7 and 10 (about 2:30).
- Present slides 3 and 6 in about 30 seconds each.
- Move details to Q&A: the slide 11 metric rows and the slide 13 search tree are backed by appendix A4 and A7.

## 3. Live demo script (slide 17)

**Rules:**
- Read every number from the screen; never quote one from memory.
- If any screen shows the `REPLAY` watermark, say so out loud.
- The demo never executes a trade; approval only creates a new portfolio version.

**Preconditions, checked 30 minutes before the start:**
- The app runs locally, with the backend and the database up. Only the needed processes are open, because the laptop is low on memory.
- Data was ingested in the last session, and the freshness badges are not `STALE` unless you intend to show that.
- The demo user exists. They have one saved, deliberately concentrated portfolio, seeded as "Core Growth" (ACADEMIC_DELIVERABLES §4), with an open concentration alert.
- `OPENROUTER_API_KEY` is set in the local `.env` and the copilot budget is configured. Never show the `.env` file on screen.
- The `REPLAY` dataset is ready, and switching to it takes one action.
- The A9 screenshots are inserted.

| Step | Action | What to say | If it fails |
|---|---|---|---|
| 1 | Sign in as the demo investor; land on Home. | "This is what Sara sees: her portfolios, market status and freshness, and one alert waiting." | Switch to `REPLAY`, and point to the watermark. |
| 2 | Markets: search NVDA, open the asset page. | "Plain-language metrics, each with its source and how fresh it is." Point to a freshness badge. | Show A9 screenshot 1. |
| 3 | Open the saved tech-heavy portfolio. | "Six holdings. It looks diversified." | Show A9 screenshot 2. |
| 4 | Open the Risk view. | Read the concentration finding and its rule evidence. "This came from an explicit rule, not from the LLM." | Show A9 screenshot 2. |
| 5 | Ask the copilot: "Why is this portfolio risky?" | Point to the tool chips and to the numbers that came from `analyze_portfolio`. "The model explains; the engine computes." | LLM off: show the template explanation and say that this is the designed fallback. |
| 6 | Generate an improved portfolio, with the goal "improve, minimal change". | "The optimiser maximises the utility on slide 12 under Sara's policy limits." | Show A9 screenshot 3. |
| 7 | Compare current vs proposed. | Read the weight changes, the metric changes and the resolved findings. "Nothing changes until Sara approves." Approve it. | Show A9 screenshot 4. |
| 8 | Add the constraint Technology ≤ 30% and run it again. | If it is feasible, show the result. If it is infeasible, show the conflict set and the relaxation options. "Infeasible and budget-exhausted are reported differently." | Show the slide 13 example. |
| 9 | Scenario Lab: run a market stress scenario (for example the 2022 rate shock). | Read the portfolio impact and the main contributors, and point to the assumptions box. | Show A9 screenshot 5. |
| 10 | Open the Intelligence Inspector for the approved decision. | Show the agent steps by loop stage, the rule-firing trace, the CSP search counters and the decision record with chain verification. "This is the reasoning behind every screen we just saw." | Show A9 screenshot 6. |

**Fallback order:**
1. `REPLAY` data, watermarked and announced.
2. LLM-off template explanations; this is a designed feature.
3. The A9 screenshots.
4. A pre-recorded video, only as a last resort and labelled as such.

## 4. Rubric coverage

Rubric: ICS 487-261 Course Projects and Topics Presentation Instructions, p3. The same table is appendix A10.

| Rubric item | Marks | Main slides | Appendix and demo |
|---|---|---|---|
| Proposing and understanding the decision problem | 9 | 2, 3, 4, 5 | A1 |
| Building the intelligence | 18 | 6–13 | A2–A8; demo step 10 |
| Supporting the decision | 8 | 5, 14, 15 | Demo steps 4–9 |
| Validation and communication | 5 | 16, 18 | A9–A12 |

Course concept to slide mapping: appendix A11 and `docs/COURSE_TRACEABILITY.md`. The page numbers are PDF page indices of the files in `references/`; printed slide numbers can differ by one.

## 5. Q&A preparation

Each member owns one area:
- Omar: data and finance.
- Osama: engines, CSP and the copilot.
- Jamal: knowledge and agents.
- Ziyad: governance and process.

**Is this real data?**
- Data comes from real providers, and every number carries its source, timestamp and freshness state: `LIVE`, `DELAYED`, `END_OF_DAY`, `MARKET_CLOSED`, `STALE`, `CACHED`, `UNAVAILABLE` or `REPLAY`.
- Replay mode is watermarked on every screen.
- Missing data is shown as unavailable, never filled in.
- State honestly which providers are live on the day (checklist item 2).

**What if the LLM is wrong?**
- The LLM never computes a financial number. Numbers come from deterministic engines through tools, and the grounding verifier checks that every number in an answer matches a tool result.
- The LLM cannot change any saved state; it can only draft a proposal that the user must approve.
- With the LLM disabled, the system still works through template explanations.

**Why not deep learning or price prediction?**
- The course and the product are about decision support with explainable reasoning, not forecasting.
- Return estimates are labelled as estimates.
- The evidence on estimation error (DeMiguel et al., 2009) is a reason to be cautious about predictive claims.
- The rule engine, optimiser and CSP can be audited; a price predictor would add risk without adding explanation.

**How do you know the optimiser is correct?**
- Formulas and solvers are tested before the UI uses them, with golden tests against known solutions and property tests (for example, weights sum to one and caps hold).
- Solver status and active constraints are shown in the diagnostics.
- Quote the actual test status from the latest run; do not claim tests that do not exist yet.

**Is the learning agent really learning?**
- The Monitoring agent (MON) is a learning agent with the four components from AG p75: performance element, critic, learning element and problem generator.
- A critic scores each alert using user feedback and the outcome 20 sessions later. The learning element then adapts the per-user alert thresholds within policy bounds, and logs each update as a reversible decision record.
- The claim is that future alert behaviour changes because of evaluated feedback. EXP-07 measures this against fixed thresholds. Storing feedback alone is not claimed as learning (`docs/INTELLIGENCE_DESIGN.md`, MON).

**What about survivorship bias?**
- Stock-level backtests use current S&P 500 constituents and are labelled "survivorship-biased (current constituents)".
- The headline experiments use ETF and asset-class universes to avoid this (`docs/FINANCIAL_MODELS.md`).

**What happens with stale data?**
- The badge changes to `STALE` or `CACHED` with the data's age.
- Analytics that depend on unavailable data show "unavailable" instead of re-weighting silently.
- If the portfolio has changed since a proposal was drafted, approving that proposal is refused (stale-proposal check).

**Is this financial advice? Do you execute trades?**
- No. Quantara supports the decision and never makes it.
- There is no trade execution, and every portfolio change needs explicit approval.
- No regulatory compliance is claimed.

## 6. Notes on how the deck was prepared

- **Speaker-note length.** The brief was cut off at "Prepare approximately 40–70 seconds". The notes assume 40–70 seconds of speech per main slide. Some run longer (slides 12–14, about 200 words); trim them while rehearsing if needed.
- **Design references.** The design reference images informed the visual style only. No third-party images are embedded.
- **Icons and diagrams.** Icons are Lucide icons rendered locally. All diagrams are drawn natively in PowerPoint and remain editable.
- **External concepts.** Concepts not covered in the supplied lectures are marked External on the slides: portfolio theory, the CML, AC-3 naming and QuickXplain.
