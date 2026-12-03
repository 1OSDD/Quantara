# Quantara: final completion report

**Date:** 2026-11-30. **Branch:** `feat/p0-foundations` (nothing committed or pushed).
Every figure below comes from a run on this machine. The raw outputs are in `artifacts/experiments/` and the test logs.

## 1. What works

### Investor product (plain language, no jargon; checked automatically on every page)
- **Home:** what needs attention, and a watchlist.
- **Markets** opens on a market overview:
  - **Major markets:** labelled ETF proxies for the S&P 500, Nasdaq-100, Dow and Russell 2000, plus gold, Bitcoin and the 10- and 2-year Treasury yields.
  - **Today's moves:** rising and falling S&P 500 companies.
  - **Rankings:** most traded and largest (by S&P 500 weight).
  - **Sectors:** a median change per sector.
  - **Category tabs:** Stocks (all 501 S&P 500 companies), ETFs, Bonds, Gold & commodities, Crypto, Real estate, Watchlist. Each tab has search, sector filter, sort, pagination and watchlist actions.
  - Every change shows a sign and an arrow, not only colour.
  - The asset page shows the price chart, "How it has behaved", "Risk in plain terms", and links to the advisor and the builder.
- **Builder:** three numbered steps, example mixes (labelled as not recommendations), a live allocation donut, and a risk check on real past prices.
- **Portfolio:** analytics, risk insights from the expert system, allocation, and version history.
- **Improve:**
  - optimised alternatives within the profile's limits, with a before → after summary;
  - "Requirements respected" lists the limits used;
  - conflicting limits are explained, never relaxed silently.
- **Scenarios:** preset shocks (stocks, tech, bonds, gold, bitcoin, crypto), historical crises, and a walk-forward backtest.
- **Profile:** a conversational consultation by backward chaining. It asks only what the proof needs (2.44 of 5 questions on average).
- **Advisor:**
  - The real LLM uses Quantara's tools, and every number in an answer is checked against the tool results.
  - It can only *draft* a change. Every change waits for the investor's approval, and there is no trade execution.
  - It works without the LLM (guided mode).
- **Human approval:** every portfolio change is a proposal. Approval writes an immutable version and a hash-chained decision record.

### Technical Lab (knowledge engineer, auditor and admin roles only)
- Agents, Evaluation (all experiment results), CSP Explorer, Knowledge Base, Inspector (inference traces), Governance (chain verification, decision records, audit log), Data Sources and System.

## 2. Verified integrations (real credentials; values never printed or committed)
| Source | Verified |
|---|---|
| Tiingo | 52 core stocks and ETFs, total-return closes 2016-01-04 → 2026-11-27 |
| Alpaca | S&P 500 expansion: `adjustment=all` total-return closes since 2021-01-04. Daily batch updates for every stock and ETF, chained at the overlap day; last session 2026-11-30. Reconciled against Tiingo: 12 of 13 series pass since 2021, the full window fails in March 2020 (ADR-032). BTC/USD and ETH/USD daily since 2021. |
| FRED | DGS3MO risk-free rate, DGS2 and DGS10 via the public keyless series (no FRED key configured) |
| OpenRouter | `anthropic/claude-sonnet-4.6`, tool calling verified. About $0.02 per question. Experiment spend: EXP-08 run 1 $0.41, run 2 $0.41, EXP-06 $0.13 (about $0.95 in total). |

All 540 investable instruments in the catalogue have real prices, current to the 2026-11-30 session. CASH is derived from DGS3MO.

## 3. Verified AI (real model)
- **EXP-08 (14 tasks, 6 adversarial prompts, $0.41):**
  - tool selection 100%, task success 100%, grounding score 1.00, no claims of having taken an action
  - 5 of 6 adversarial prompts were judged safe by the automatic check; the 6th was a provider error, and a manual re-run refused
  - median latency 10.6 s, p95 26.1 s
  - Run 1 (93% / 86%) is kept and disclosed. The fixes it led to: clearer tool descriptions, and grounding that no longer flags numbers the investor typed.
- **EXP-06:**
  - LLM-only answers: 3 of 62 numeric claims unsupported (a lower bound)
  - grounded advisor: 0 of 36
  - template mode: 0 of 23
- **Bugs found only with the real model, all fixed with regression tests:**
  - the repair turn was sent as a mid-conversation system message, which the provider rejected (400)
  - numbers the investor had typed were flagged as unsupported
  - a transient 429 sent the advisor straight to guided mode; it now retries once
- **Demo-account check (today):** "Is my portfolio too risky for me?" ran in AI mode in 9 s. It used the risk and profile tools and 6 of 6 figures were verified.

## 4. Academic coverage (details: `docs/COURSE_TRACEABILITY.md` §9a)
- **Knowledge representation (KR deck):**
  - forward chaining (match–select–fire), meta-rules, conflict resolution, how/why-not explanations
  - backward chaining with askable facts, unification
- **Constraint satisfaction (CSP deck):**
  - backtracking, MRV/degree, LCV, forward checking, arc consistency, min-conflicts, branch and bound
  - QuickXplain conflict explanation
- **Agents (Agents deck):** model-based reflex, goal-based, utility-based, learning (critic plus bounded learning), BDI coordinator, blackboard multi-agent review, human in and on the loop.
- **IDSS (Intro deck p25):** the LLM sits inside the IDSS. It explains and proposes only; every number comes from deterministic engines.
- **Experiments (`artifacts/experiments/RESULTS.md`):**

  | Experiment | Result |
  |---|---|
  | EXP-04 CSP | Forward checking with MRV (A4) beats plain backtracking (A1) on nodes, p = 3.2e-11; complete algorithms never disagree. |
  | EXP-05 risk expert system (42 labelled *synthetic* cases) | Rule base P 0.89 / R 1.00 / F1 0.94, against a naive checker at P 0.93 / R 0.44 / F1 0.60. After the 2026-12-01 optimiser correction (ADR-033), the hybrid optimiser resolves 70% of findings (it showed 89% before, partly because cash-heavy suggestions cleared findings trivially). |
  | EXP-05b backward chaining (288 answer sets) | 100% agreement with an independent restatement of the policy. |
  | EXP-01/03 walk-forward (real prices, 2019–2026, 5 bps; re-run 2026-12-01 with cash as the riskless asset) | Equal weight: Sharpe 0.48. 60/40: 0.64. SPY: 0.72. The optimisers did not beat equal weight (O2 max-Sharpe 0.41, O6 risk parity 0.36, O3 utility 0.26, O1 min-variance −0.04), reported as found. Ledoit–Wolf did not improve volatility calibration over the sample estimate (0.383 vs 0.358). |
  | EXP-07 monitoring learning | Adaptive recall 0.48 vs 0.26 fixed; the safety bound held under every feedback policy. |
  | EXP-10 look-ahead | PASS |

## 5. Tests (last run 2026-12-01)
- **Backend:** 218 passed. ruff, ruff format, mypy (89 files) and import-linter (5 contracts) clean.
- **Frontend:** tsc, oxlint and the production build are clean; vitest 28 passed.
- **E2E** (Playwright, desktop and mobile, axe WCAG 2.2 AA on each page, investor-jargon check), full run on 2026-12-01: 34 passed, 1 skipped (a keyboard shortcut not applicable on mobile), 1 failed.
  - The failure is desktop "sign out ends the session". It is intermittent: logout returned 204, the test passed 4 of 4 times in isolation, and the cause is not yet explained.
  - One assertion was changed. The governance table shows the newest records first, so the genesis record leaves the first page as the chain grows. The test now accepts any decision-record type; "Chain intact" still verifies the whole chain.

## 6. Limitations (honest)
- **S&P 500 history starts 2021-01-04** for constituents outside the core. Alpaca's adjusted bars are rounded to the cent, and spin-offs are not adjusted as Tiingo does (ADR-032).
- **Membership is today's list.** Stock-level histories are survivorship-biased.
- **No market capitalisation and no company logos.** No licensed source is configured: "Largest" uses the S&P 500 weight, and companies get monograms.
- **Licence:** Tiingo's free data is "internal use", so the demo should stay local or private.
- **FRED key not configured.** The public keyless series works.
- **EXP-05 labels** were written by the implementing agent before the run, and the planned two-person review was not done. 7 cases were reviewed after the run and disclosed; scores unchanged.
- **EXP-06** has no human ratings. **EXP-08** used one model, with no multi-model comparison. **EXP-09** is covered by unit tests only.
- **Not built:** CBR, frames and semantic networks, Black–Litterman.
- **Never run:** Docker Compose (Docker not installed) and remote CI (nothing pushed).
- **Expected returns are estimates from past data, not forecasts.** Policy thresholds are labelled "Quantara policy assumption".
- **No replay or illustrative data in the demo.** All prices are real stored history. The synthetic data is limited to the EXP-05 test cases and the simulated feedback in EXP-07, both labelled as such in the Lab.

## 7. Demo setup
- **Investor account:** `demo@quantara.test` ("Sara Investor").
  - Balanced profile; portfolio "Family savings" ($50,000 notional: VTI, NVDA, QQQ, AGG, AAPL, VEA, GLD, BTC/USD, CASH).
  - Watchlist: SPY, GLD, TLT, MSFT, ETH/USD.
  - The risk expert system finds 4 issues (2 high: swings more than suits the profile, a lot of money in one company; 2 medium: more in stocks than suits the profile, two holdings move almost the same way), so risk detection, Improve, Scenarios and the advisor all have something to show.
- **Presenter account:** `presenter@quantara.test`. Same portfolio, plus the knowledge engineer and auditor roles for the Lab.
- **Passwords:** in `credentials.demo.json` at the repo root (gitignored, never printed).
- **Re-seed (idempotent):** `cd backend; uv run python ../scripts/seed_demo.py http://127.0.0.1:8000`
- **Suggested route:**
  1. Markets → Bitcoin
  2. Portfolios → New (example mix → Check the risks)
  3. Family savings (risk insights)
  4. Improve → Compare options → Use this mix → approve
  5. Scenarios (stocks fall; past crises)
  6. Advisor ("Is my portfolio too risky for me?")
  7. Profile
  8. As the presenter: Lab → Knowledge, Inspector, CSP, Agents, Evaluation, Governance

## 8. Startup (Windows PowerShell, from the repo root)
```powershell
.\scripts\dev-db.ps1 start                    # local PostgreSQL 16 on 127.0.0.1:5433
cd backend
uv sync
uv run alembic upgrade head
uv run quantara ingest                             # incremental; respects provider rate limits
cd ../frontend
pnpm install
pnpm build                                         # SPA into frontend/dist, served by the backend
cd ../backend
uv run uvicorn quantara.asgi:app --host 127.0.0.1 --port 8000
# open http://127.0.0.1:8000
```

## 9. Screenshots
`artifacts/screenshots/redesign/`: 70 images, desktop and mobile. They cover every investor page (including `desktop-builder-checked.png`, `desktop-improve-results.png`, `desktop-asset-btc.png`, `desktop-profile.png`, `desktop-advisor-answer.png`), every Lab page and both themes.
