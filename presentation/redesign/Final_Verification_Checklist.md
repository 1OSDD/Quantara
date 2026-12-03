# Final verification checklist

Check every item against the finished application before presenting.

- **✓ verified** means it was confirmed against the repository on 30 Nov 2026.
- **☐** means you need to check it.

If a claim turns out to be false, change the slide text or the spoken line. Do not present it as true.

## Team and logistics
- ☐ Confirm Jamal Alfayez as Knowledge Engineer (slides 1 and 6). The assignment is still proposed.
- ✓ The names match the original proposal: Ziyad Alsaedi, Osama Alghamdi, Omar Alharbi, Jamal Alfayez.
- ✓ The instructor's name, Prof. Dr. Tarek Helmy El-Basuny, matches the course files.
- ☐ The persona "Tarek" has the same first name as the instructor. Decide whether you are comfortable with that. If not, change the name in the HTML (slides 1, 2, 4, 8, 9, 10, 11) and in the rehearsal guide.
- ☐ Confirm the presentation date. The course schedule listed 26-11-2026, which has passed.
- ☐ Confirm the time limit. The deck is planned for about 14.5 minutes including the demo.
- ☐ Confirm the instructor's policy on disclosing use of AI tools.

## Example portfolio (slides 1, 2, 4, 8, 9, 10, 11)
The values are illustrative and labelled as such.
- ✓ NVDA, MSFT, AAPL, XLK and SPY are in Quantara's instrument catalogue; so are GLD, IEF, TLT, BTC and ETH.
- ✓ 80% is the direct technology share: NVDA 25 + MSFT 20 + AAPL 20 + XLK 15. The slides say so, and slide 2 notes that the S&P 500 fund adds indirect exposure.
- ✓ The Growth profile's industry limit is 35% (`risk_limits.yaml`). Recheck if the policy version changes.
- ✓ The single-company limit of 15% and the crypto limit of 10% shown on the cover match the Growth policy.
- ✓ The "One industry dominates" rule exists in the risk rule base.
- ☐ Load Tarek's portfolio in the finished app and confirm that the finding shown matches slides 1, 4 and 8.
- ☐ The alternative (30/40/20/10) is illustrative. If the real optimizer proposes different weights, say so out loud or update slides 1, 4, 9, 10 and 11 together.

## Slide-by-slide claims

**Slide 3.** "Ask an AI investment advisor"
- ☐ The advisor must work in the finished app. See slide 11.

**Slides 1 and 4.** Designed interfaces, labelled "Illustrative interface".
- ✓ The investor UI has Home, Markets, Portfolios, Advisor and Profile, a freshness badge, plain-language risk insights and approval of changes (STATUS.md, M3 and M4).
- ☐ The cover's "Exposure against your limits" panel is a design. If the app does not show it, keep the label and do not claim it.

**Slide 5.** Agents coordinate the work; governance surrounds it.
- ✓ Governance pieces exist: access control, approval of every change, decision records.
- ☐ The agents layer exists. On 30 Nov 2026 `backend/src/quantara/agents` was an empty package ("agents and governance" was the next milestone).

**Slide 6.** Data providers.
- ✓ Provider adapters exist for Alpaca (stocks and crypto), Tiingo and FRED.
- ☐ Each provider is live on the day. On 30 Nov 2026 only Alpaca crypto (BTC, ETH) and FRED (3-month Treasury rate) had live data; the Tiingo and Alpaca stock keys were pending. Do not present a provider as working if it has no data.

**Slide 7.** Agents (five, after the 1 Dec revision).
- ✓ The Risk, Optimization and AI Advisor types match `docs/INTELLIGENCE_DESIGN.md`. Market Data and Investor Profiling carry no type label.
- ☐ The five agents run as agents in the system. If not, present them as "designed". The work behind the Market Data, Investor Profiling, Risk and Optimization agents exists as services; there is no agent runtime.
- ☐ The loop diagram still shows Monitor and Learn as stages of the general agent cycle. No agent on the slide learns, so do not present those stages as working features.

**Slide 8.** Knowledge representation.
- ✓ Forward chaining and "how"/"why not" explanations are implemented and tested.
- ✓ Each instrument's sector and asset class are stored in the instrument catalogue. The semantic-network example is drawn from those fields.
- ☐ There is no semantic-network engine: no graph is stored or traversed. If asked, say the catalogue stores these relations as fields.

**Slide 9.** Risk analysis.
- ✓ The analytics engine computes concentration, correlation, volatility, the Sharpe ratio and drawdown.
- ✓ The slide makes no claim about lower measured volatility for the alternative.

**Slide 10.** Optimization and CSP.
- ✓ The CVXPY optimizer (minimum variance, maximum Sharpe, frontier, CML) and the CSP solver (backtracking, MRV, LCV, forward checking) are implemented (STATUS.md, M4).
- ✓ The worked example is correct. With a 10% grid, total = 100%, technology ≤ 35% and gold = 10%:
  - MRV picks gold first, because it has one value.
  - LCV picks technology 30%: it leaves 7 values each for broad market and bonds, against 6, 5 and 4 for 20%, 10% and 0%.
  - Forward checking leaves broad market + bonds = 60%.
  - 30/40/20/10 is one feasible allocation. There are 22 in total; that count was removed from the slide.
- ✓ The frontier chart is labelled "Illustrative sketch". The tangency point and the CML are drawn with correct geometry.

**Slide 11.** AI advisor.
- ☐ The advisor runs through OpenRouter with tool calling. On 30 Nov 2026 it was **not built**: `copilot` was an empty package and the API key was pending.
- ☐ The answers show their evidence, and the advisor cannot change the portfolio.
- ☐ Keep the "Illustrative conversation" label unless you replace it with a real session.

**Slide 12.** Ethics and governance.
- ✓ Access control, approval of every portfolio change, and tamper-evident decision records are implemented and tested.
- ✓ The same rule base and policy apply to every investor with the same profile.
- ☐ Validation before showing a recommendation is in place. The optimizer runs a risk re-check, but confirm the full flow.
- ☐ The privacy rule (only the data an answer needs is sent to the AI) is in place. It depends on the advisor.

**Slide 13.** Evaluation.
- ✓ Test counts from STATUS.md, last run 30 Nov 2026:
  - Backend: 185 passed.
  - Frontend: 23 passed.
  - End-to-end: 29 passed (desktop 15; mobile 14, plus 1 skipped), with WCAG 2.2 AA scans.
- ✓ Every bullet on the slide matches a named test:
  - analytics golden tests;
  - optimizer closed-form tests;
  - inference engine chaining and explanation tests;
  - CSP lecture problems and the 8-queens heuristic test;
  - approval, isolation and tamper-detection tests.
- ☐ Re-run the tests on the presentation day and update the numbers and date.
- ☐ These are **not** on the slide because they had no results on 30 Nov 2026. Add them only with measured results:
  - out-of-sample comparison with equal weighting;
  - CSP heuristics against plain backtracking on the allocation problem (EXP-04);
  - checks that the AI's numbers are grounded;
  - usability tasks.

## Demo readiness
- ☐ The app starts on the presentation laptop. Close other programs, because memory is tight.
- ☐ Tarek's "Core Growth" demo portfolio exists with the slide weights.
- ☐ Replay mode is ready, and its watermark is visible.
- ☐ The plain explanation without the AI works.
- ☐ No secrets are visible on screen.

## Files
- ✓ The HTML deck has 14 slides and works offline. Fonts and images are in `assets/`. Keyboard navigation was tested.
- ✓ The PDF was exported from the same HTML with Microsoft Edge (Chromium): 14 pages, 1920×1080 each.
- ✓ Every slide was rendered and inspected. No element overflows its slide.
- ✓ Images in use: storm, map and forum. All are public domain (The Met Open Access, CC0); see `assets/img/CREDITS.json`.
- ✓ The pantheon, temple, justice, magic-square and ionic images were deleted.
- ✓ The fonts use the SIL Open Font License.
- ✓ References and credits are in `Internal_References.md`, not on the slides.
- ✓ The old PowerPoint deck is unchanged in `presentation/`.
