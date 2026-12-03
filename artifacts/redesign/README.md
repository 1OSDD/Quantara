# Design overhaul: review pack (2026-12-03, ADR-040)

This work is not committed. It is waiting for the owner's review.

| Folder | What it holds |
|---|---|
| `before/` | 35 screenshots of the app at commit 995a5f2. Sizes are 1440×900 and 390×844, light and dark. |
| `after/` | The same pages at the same sizes after the overhaul. It also has `welcome-390-dark.png`, which has no "before". |
| `compare/` | Before and after side by side, one image per page. |
| `studio/` | Portfolio Studio demonstration frames, recorded by `frontend/e2e/studio.spec.ts`. Frames 01–07 are the desktop flow; m01–m03 are the phone flow. |
| `final/` | Final refinements (2026-12-03): welcome, sign-in, registration, password recovery, home, asset detail (with a chart scrub), portfolios, Advisor and Settings at 360, 390, 430, 1280, 1440 and 1920 px, light and dark (`-scrub` = finger or cursor on the chart). |
| `visual/` | 102 screenshots from the regression visual review at 360–1920 px in both themes (67 MB; probably not worth committing). |

All screenshots come from browser emulation in Playwright Chrome. Nothing was tested on a physical device.

## Creative direction: "Frame and Sheet"
- **One frame for the whole journey.** A navy frame holds everything: the app header and side rail, the cover on the welcome and sign-in pages, the onboarding header, and the top band of the sign-in pages on phones. The work happens on a paper "sheet" with a rounded corner that scrolls independently. Brass marks the frame's highlights: the logo, the active-page bar, the main buttons on the frame, and numerals. Ultramarine stays the only colour for actions on the sheet.
- **Editorial rather than dashboard.** Headings use a serif in sentence case, with no tracked capitals. Lists are ruled with hairlines instead of grids of identical cards. One hero number per page shows what matters, and secondary measures sit in a "More measures" section.
- **Custom navigation icons.** Each has an outline and a filled form, and the active page uses the filled form. Lucide icons are kept only for in-page actions.
- **Visualisations built for the questions investors ask:**
  - an allocation ribbon (the whole mix in one bar, with hover linked to the legend);
  - a risk bearing (the yearly swing against the profile's limit, with the limit labelled as a policy assumption);
  - a growth area with a crosshair;
  - money-versus-risk bars per holding;
  - the version history drawn as ribbons;
  - market movers with bars on one comparable scale, and sectors as sorted diverging bars.
- **Dark mode designed on its own**, not inverted. Chart segment labels pick dark or light text from the colour of each segment.
- **Motion only answers actions.** A newly added holding is highlighted, and the ring and ribbon ease to their new values. Financial figures never count up, and reduced-motion settings remove all motion.

## Portfolio Studio
Every interaction listed below is covered by an e2e test.
- **Ways to add an investment:**
  - drag from the library onto the portfolio (desktop);
  - press + (touch, keyboard and screen readers);
  - pick from a bottom sheet (phones);
  - a "Start a portfolio with this" link from Markets and from each asset page.
- **Shaping the mix:** each holding has a slider in 0.5% steps, steppers of ±1% and an exact-entry box. Holdings can be removed with an Undo toast, and Ctrl/⌘+Z also undoes.
- **Other holdings never change silently.** The ring shows the total, how much is left and how much over 100% the mix is. Whole-mix actions say exactly what they will do: "Split evenly", "Fill the remaining X% in proportion" and "Scale down to 100%".
- **The draft check is not saved.** It runs only once the mix totals 100% and has stopped changing for about 0.7 s, and it is labelled "Draft check · Not saved". Creating a portfolio still leads to a review, and nothing is saved until the investor approves it.

## Data freshness: what was wrong and what changed
1. **Root cause.** Alpaca's free plan refuses SIP data from the last 15 minutes. Evening requests whose end date was today got HTTP 403, so every equity and ETF stayed one session behind.
   - **Fix:** `providers.alpaca_stock_end` caps the request's end time outside that window. It has a unit test and was checked against the live API.
2. **Stale alerts never closed.** The monitor now marks a stale-price alert "resolved" when prices catch up. Migration `0006_alert_resolved` is additive, and the local database is already on it. Open stale alerts on other local accounts will close the next time the monitor runs for each of them.
3. **When a delay counts.** A delay is "material" only when it is 2 or more completed sessions behind (`risk_limits.yaml` 1.4.0, a Quantara policy assumption). A one-session delay is still shown by its date and never presented as current, but it no longer raises a warning.
4. **How the interface shows freshness:**
   - a quiet "Closing prices, Dec 2, 2026" line instead of Stale badges and warning triangles;
   - a material issue is stated once, beside the analysis it affects;
   - methodology notes, including the look-through limitation, sit in a closed "About this analysis" section;
   - replay and cached values keep their badges, and diagnostics live in the Lab.

## Other fixes found during the work
- **Duplicate alert.** The monitor raised the volatility finding twice, once as its own alert and once as the risk-band alert. Now it raises it only once.
- **Optimiser failure (HTTP 500).** The optimiser failed for crypto-only portfolios whenever the estimation window began on a weekend, before the first benchmark close. This bug existed before the redesign and its effect depended on the date. It is fixed, with a regression test.
- **Ship engraving overlapping the text** on the sign-in and registration cover. Fixed structurally: the art now fills only the space below the text.
- **Advisor height.** The Advisor fills the space between the header and the tabs exactly, so the page doesn't scroll, the columns scroll independently and the composer stays in place. Measured at 1440 and 390 px.

## Verification
- **Backend:** 296 tests pass. ruff, format, mypy and import-linter are clean.
- **Frontend:** tsc, oxlint and the build are clean, and 54 Vitest tests pass.
- **End-to-end:** 53 tests pass and 3 are skipped by design. Every scanned page passes the axe WCAG 2.2 AA checks.
- **Visual:** no horizontal overflow at any width from 360 to 1920 px.

## Limitations
- No physical-device testing was done.
- The welcome-page engraving runs behind the header navigation; this is legible but busy.
- A server started before these changes, such as the one on port 8000, needs a restart to pick up the backend fixes.
