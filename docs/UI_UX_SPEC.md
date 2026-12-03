# UI/UX Specification and Design System

## 1. Design intent

**Identity: "precision instrument."**

Quantara should feel like a well-made scientific instrument. It should be calm, exact and fast, and it should be honest about uncertainty.

The goal is trust through clarity, not spectacle. The design draws on patterns from professional tools without copying them:

- Linear: speed, keyboard-first use, restrained chrome.
- Stripe Dashboard: typographic hierarchy, data density with whitespace, excellent empty and error states.
- Portfolio analytics and research platforms: information-dense tables, linked charts.
- Modern brokerages: simple allocation flows.

### 1.1 Design principles

1. **Evidence over decoration.**
   - Every chart answers a question named in its title (e.g. "Where does your risk come from?").
   - No decorative charts, gradients, glassmorphism or stock imagery.
2. **Numbers are first-class.**
   - Tabular figures; consistent units and precision.
   - Every number carries its provenance and freshness on hover or focus.
3. **Progressive disclosure.**
   - The investor sees a conclusion with its evidence.
   - One click opens "How?". A second click opens the Inspector trace.
4. **One primary action per view.** Secondary actions are quieter.
5. **Honest states.**
   - Loading, empty, stale, unavailable and error states are designed, not left as defaults.
   - `REPLAY` mode is impossible to miss.
6. **Keyboard and screen-reader complete.**
   - Command palette (⌘/Ctrl+K).
   - Visible focus.
   - Charts have accessible data-table fallbacks.
7. **Context continuity.**
   - The Copilot and the Inspector always know which portfolio, tab and selection you are looking at.

## 2. Visual language

> **Shipped design system (2026-12-03, ADR-040).** §2.0 records what is implemented in `frontend/src/styles.css` and `src/design-system/tokens.ts`. It supersedes the graphite values in §2.1–2.5, which are kept as the original plan.

### 2.0 Implemented: "Frame and Sheet"

Art direction: a navy *frame* (header, side rail, the public pages' cover) holding a paper *sheet* where the work happens. Warm paper in light, deep midnight in dark (designed separately, not inverted). One ultramarine accent for actions, brass for the frame's highlights, editorial serif headings in sentence case, and engraved artwork only on the public pages and first screens. No gradients on data, no decorative charts, no tracked capitals, no grids of identical cards.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | #F3EFE6 | #0A1128 | Sheet (page) background |
| `--surface` / `--surface-2` | #FFFDF9 / #ECE7DB | #10193A / #16214A | Raised areas / insets |
| `--border` / `--border-strong` | #DCD5C6 / #7C8196 | #253263 / #6E7BAE | Hairlines / controls |
| `--text` / `--text-muted` / `--text-subtle` | #0F1733 / #3A4058 / #585D71 | #EFE9DB / #C6CEEA / #A6B0D6 | Text levels (WCAG AA, checked in `tokens.test.ts` and by axe in e2e) |
| `--accent` | #2340B0 | #A4B6F7 | Actions, links, focus |
| `--frame` / `--frame-2` | #0F1838 / #1A2550 | #050917 / #111A38 | Header and rail / controls on the frame |
| `--frame-fg` / `--frame-muted` | #EEE9DC / #A9B1D0 | #EDE7D8 / #9CA6CB | Text on the frame (AA on both frame tones) |
| `--brass` | #D9AA57 | #E6B862 | Mark, active rail bar, frame buttons, numbering |
| `--positive` / `--negative` / `--warning` | #0B6B3A / #B3261E / #8A4B00 | #6FD39B / #FF968A / #F2C25A | Status, always with a sign or word |
| `--replay`, `--seg-*`, `--ac-*` | see `styles.css` | see `styles.css` | Replay watermark, chart series, asset classes |

- **Shell:**
  - On md and up, the grid is rail, header and sheet; the sheet has a rounded top-left corner and scrolls by itself, starting at the top on each navigation.
  - The rail is 232 px wide expanded and 76 px collapsed. The active destination shows a brass bar and the filled form of its icon.
  - Phones get a 60 px navy header and bottom tabs.
- **Icons:** a custom navigation set in `components/brand/nav-icons.tsx` (Home, Markets, Portfolios, Advisor, Profile, Settings and the Lab pages), on a 24 px grid with outline and filled forms. Lucide is used for in-page actions.
- **Visualisations** (`components/viz/portfolio-viz.tsx`):
  - an allocation ribbon (one bar for the whole mix, linked hover with its legend);
  - a risk bearing (yearly swing against the profile's limit, with the limit labelled as a policy assumption);
  - a growth area (change from the first point, crosshair readout, fixed height).
  - On the portfolio page, holdings show money-versus-risk bars, and the version history is drawn as ribbons.
- **Portfolio Studio** (`/portfolios/new`):
  - Library with search and categories. Drag and drop works on pointer devices; + buttons cover touch, keyboard and screen readers. On phones and tablets the library opens as a bottom sheet.
  - An allocation ring shows the total, what is left and any over-allocation.
  - Each holding has a slider (0.5% steps), ±1% steppers and exact entry, plus remove with undo and Ctrl/⌘+Z.
  - Whole-mix actions say what they do before they run.
  - The draft check runs once the mix is complete and has settled. Creating leads to the usual review and approval.
- **Freshness in the interface** (`docs/MARKET_DATA_RESEARCH.md` §6):
  - Sections carry a quiet line such as "Closing prices, Dec 2, 2026". An older close is shown by its date ("close of …"), never as current.
  - Only material issues, as decided by the policy-gated risk rule and the monitor, appear as a plain line beside the analysis. Other notes sit in "About this analysis".
  - Replay and cached values keep their badges. Diagnostics live in the Lab.
- **Type:** Instrument Serif (headings, figures in heroes), Instrument Sans (interface), IBM Plex Mono (Lab tables). Figures use tabular numerals. Fonts are self-hosted WOFF2.
- **Motion:** `--ease-out` cubic-bezier(0.22, 1, 0.36, 1); 120/200/320 ms. Motion answers actions: ring segments and ribbon shares ease to new values, a newly added holding briefly highlights, sheets slide up. Financial values never count up. `prefers-reduced-motion` removes all of it.
- **Theme:** `system` by default; the choice is saved to the account and follows the user to every device.
- **Mobile:**
  - bottom tabs at least 56 px tall;
  - library and pickers as bottom sheets;
  - safe-area insets and `100dvh`;
  - inputs at least 16 px, so iOS does not zoom;
  - the Advisor fills exactly the space between header and tabs.
- **Installable app:** manifest, maskable icon, offline page (ADR-038).

### 2.1 Color tokens

Colors are defined as CSS variables in OKLCH, with hex values given for reference only. Light and dark themes are equal citizens. Dark is the default for the Intelligence section; the user's preference is respected everywhere.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | #FBFBFA | #0E1012 | Page background |
| `--surface` | #FFFFFF | #15181B | Panels |
| `--surface-2` | #F4F4F2 | #1B1F23 | Insets, table headers |
| `--border` | #E4E4E0 | #2A2F35 | Hairlines (1px) |
| `--border-strong` | #8A9096 | #5E666E | Input and control outlines (≥ 3:1 for UI components) |
| `--text` | #16181A | #E8EAEC | Primary text |
| `--text-muted` | #5B6166 | #9AA2A9 | Secondary text |
| `--text-subtle` | #656B71 | #8A929A | Captions, metadata (still ≥ 4.5:1 on every surface) |
| `--accent` | #0F6E6A (deep teal) | #3FBFB5 | Brand, primary actions, focus ring |
| `--accent-hover` | #0B5A57 | #5ACFC6 | Hover/pressed state of primary actions |
| `--accent-fg` | #FFFFFF | #06201E | Text on accent fills |
| `--accent-weak` | #E3F2F0 | #12302E | Selected rows, chips |
| `--positive` | #1F7A4D | #4CC38A | Gains (always paired with a sign and an arrow) |
| `--negative` | #B4362B | #F07167 | Losses (always paired with a sign and an arrow) |
| `--warning` | #935808 | #F2B347 | Stale data, caution |
| `--info` | #2F5DA8 | #79A6F2 | Informational |
| `--replay` | #6B3FA0 | #B48CF2 | Replay watermark |

**P0 token review (2026-11-30).** The tokens are implemented in `frontend/src/design-system/tokens.ts`, mirrored in `styles.css`. `tokens.test.ts` asserts that the two match and that every text/background pair meets the contrast rule. Changes from the Phase 01 table:
- Light `--warning` went from #A8650B (4.48:1 on `--bg` and 4.21:1 on `--surface-2`, which fails AA) to **#935808** (≥ 5.2:1 on every surface).
- Added `--text-subtle`, `--border-strong`, `--accent-hover` and `--accent-fg`, which the components needed.
- Hex values are the source of truth. OKLCH conversion is deferred because it adds nothing testable.

**Color rules:**

- Contrast must be ≥ 4.5:1 for text and ≥ 3:1 for UI glyphs. This is verified in CI with a token contrast test.
- Red and green are never the only carrier of meaning. Signs (+/−), arrows (▲/▼) and labels are always present.
- A colorblind-safe alternate palette (blue/orange for gains and losses) is available as a setting.

**Data-visualization palette:**

- Categorical: 8 hues tuned for CVD distinguishability, with assets mapped to colors stably by asset class:
  - equity: blue family
  - fixed income: teal
  - commodity/gold: ochre
  - crypto: violet
  - cash: grey
- Sequential: single-hue teal ramp for heatmaps of magnitude.
- Diverging: blue ↔ grey ↔ orange for correlation, with 0 at neutral grey.
- The palette will be validated with the `dataviz` method at implementation time (P1).

### 2.2 Typography

- **Families:**
  - Geist Sans for UI text.
  - Geist Mono for numbers in tables and code/trace views.
  - Both are open-source (OFL) and self-hosted.
  - All numeric cells use `font-variant-numeric: tabular-nums`.
- **Scale** (rem, 1rem = 16px):

  | Size | Use |
  |---|---|
  | 0.75 | Captions, badges |
  | 0.8125 | Dense tables |
  | 0.875 | Body-small |
  | 1 | Body |
  | 1.125 | Section headings |
  | 1.375 | Page titles |
  | 1.75 | Hero metrics |
  | 2.25 | Onboarding only |

- **Weights:** 400 and 500 for most text; 600 for headings. No weights above 600.
- **Line height:** 1.5 for body text, 1.25 for headings.

### 2.3 Spacing, grid and shape

- **Spacing scale:** 4px base (4, 8, 12, 16, 24, 32, 48, 64).
- **Desktop layout grid:** 12 columns, 24px gutters, max content width 1440px.
- **Workspace pages:** 2-pane layout (content plus a collapsible right rail for the Copilot or Inspector, 380–480px).
- **Shape:**
  - Border radius 6px for controls, 10px for panels.
  - Shadows only for overlays (popover, dialog).
  - Panels use hairline borders rather than cards-within-cards.
- **Density modes:** comfortable (default) and compact (tables −25% row height).

### 2.4 Motion

- Transitions take 120–180ms with ease-out, for state feedback only.
- No animated number counters on financial values. Values change instantly, with a subtle 600ms background flash on update.
- `prefers-reduced-motion` disables the flashes and the LIVE pulse.

### 2.5 Iconography

- Lucide icon set, 16 and 20px, 1.5px stroke.
- Brand mark: a minimal "Q" formed by an efficient-frontier arc and a tangent line. This will be designed in P1.

## 3. Information architecture (ADR-028)

```
Quantara
├── Home (overview: portfolios summary, alerts, market status, recent decisions)
├── Markets
│   ├── Explorer (overview + search + screener)
│   ├── Asset detail (/markets/:symbol)
│   └── Watchlists
├── Portfolios
│   ├── List
│   └── Workspace (/portfolios/:id/:tab)
│       ├── Holdings (Builder)
│       ├── Risk
│       ├── Optimize (frontier, alternatives, CSP)
│       ├── Scenarios
│       ├── Backtest
│       └── History (versions, proposals, decision records)
├── Profile (consultation, classes, restrictions, versions)
├── Copilot (full page; also a right-rail panel everywhere)
├── ── Intelligence ──
├── Inspector (/inspector/sessions/:id …)
├── Knowledge Base (rules, frames, semantic net, scripts, releases)
├── Governance Center
├── Data Sources
└── Settings (account, appearance, privacy, LLM, notifications)
```

**Navigation:**

- **Left sidebar:** collapsible, with icons and labels. "Intelligence" is a visually separated group.
- **Top bar:**
  - global search / command palette
  - market status pill ("NYSE Open · 14:32 ET" or "Closed · next open Mon 09:30 ET")
  - data freshness summary (worst state among visible values)
  - Copilot toggle
  - user menu
- **Mobile (<768px):**
  - Bottom tab bar with Home, Markets, Portfolios, Copilot and More.
  - The Workspace tabs become a segmented control.
  - The Inspector is read-only and simplified.
- **"Inspect" affordance:** every recommendation, finding, alert and proposal has an `Inspect` link that deep-links to the real session trace.

## 4. Core components

| Component | Spec |
|---|---|
| `Metric` | Value + unit + delta (optional) + `FreshnessBadge`. The hover/focus card shows source, as_of, dataset snapshot, method and window. The unavailable state shows an em dash plus a reason. |
| `FreshnessBadge` | States from `docs/MARKET_DATA_RESEARCH.md` §6. Color + icon + text, never color alone. |
| `Finding` | Severity chip (High/Medium/Low/Info), title, one-sentence evidence, "Why?", "Inspect", and suggested action. |
| `ProposalCard` | Weight diff bars, metric deltas, findings resolved/introduced, constraint status, and Approve/Reject (with reason). Requires double confirmation if turnover exceeds 20% or a policy override is involved. |
| `DataTable` | Virtualised; sortable; column chooser; sticky header and first column; numeric right-aligned; CSV export of visible data with provenance header. |
| `ChartFrame` | Title as a question, subtitle with method/window, legend, "View data" toggle (accessible table), and a limitations footnote. |
| `TraceViewer` | Timeline of steps; expandable JSON-like panels using a mono font; fact chips link to provenance. |
| `SearchTree` | Collapsible tree (ECharts tree or custom SVG). Node color indicates consistent, pruned by FC/AC, backtracked or solution. Side panel shows domains at the node. Keyboard navigable. |
| `ConstraintEditor` | Rows of typed constraints with hard/soft toggle, priority and relaxability flag; live feasibility indicator. |
| `CommandPalette` | Navigate, search assets, run actions ("Run stress test on Core Growth"). |
| `CopilotPanel` | Context chip, message list with blocks, tool activity disclosure ("Used: analyze_portfolio, diagnose_risk"), grounding marker for unverified numbers, and a "View what was sent" link. |
| `ReplayBanner` | Persistent top banner in the `--replay` color: "Replay mode — data as of 2024-03-15. Not live." |

## 5. Page specifications

For each page:
- **Purpose:** the question the page answers.
- **Primary action**
- **Key content**
- **States**

1. **Home**
   - Purpose: "What needs my attention?"
   - Content: portfolio summary rows (value index, 1D/1M change, risk band vs profile, open findings count), alerts inbox, pending proposals, market status and benchmark proxies, recent decisions.
   - Empty state: onboarding checklist (create profile → build first portfolio).
2. **Markets › Explorer**
   - Overview strip: benchmark proxies, sectors heat-strip (1D/1M/YTD selectable), rates.
   - Below the strip: search plus a screener table.
   - Primary action: open an asset.
3. **Asset detail**
   - Header: name, ticker, type tag, investable/benchmark tag, price with freshness, and "Add to portfolio / watchlist".
   - Tabs:
     - Overview: chart, key metrics, profile, sector.
     - Risk: vol cones, drawdowns, correlations.
     - Fundamentals: EDGAR, with filing dates.
     - Holdings: ETF look-through, where available.
   - Right rail: "Impact on [portfolio]" (FR-MKT-09).
4. **Portfolios › Workspace**
   - Sticky header: name, version, value index, profile-fit indicator, and an Unsaved-changes bar.
   - Tabs:
     - **Holdings:** editable table (weight/amount, lock, remove), allocation validator, exposure treemap, "Analyze" summary.
     - **Risk:** metric grid, findings list (sorted by severity), risk contribution bars, clustered correlation heatmap, VaR/CVaR panel, "Why did risk change?".
     - **Optimize:**
       1. Choose goal and estimator.
       2. Constraints editor.
       3. Run.
       4. Frontier chart (current, alternatives, equal weight, tangency and CML).
       5. Alternatives table with utility/MCDA.
       6. Proposal card.
       - The CSP panel shows feasibility, conflicts and relaxations.
       - The "Advanced" drawer has solver diagnostics.
     - **Scenarios:** library cards plus a custom builder; result waterfall by contributor; uncertainty band; assumptions box.
     - **Backtest:** config form; equity curve with drawdown; metrics table vs baselines; bias notices.
     - **History:** version timeline with diffs, proposals (pending/approved/rejected) and decision records.
5. **Profile**
   - Consultation flow: one question per screen on mobile, a grouped form on desktop. "Why this question?" is always shown.
   - Results: tolerance and capacity dials (discrete steps, not gauges), the final class, constraints derived, contradictions, and an editable answers list.
6. **Copilot (full page)**
   - Conversation list plus the chat.
   - Suggested prompts are generated from the current state (e.g. "3 high findings in Core Growth — explain them").
7. **Inspector**
   - Session list, filterable by goal, portfolio and date.
   - Session view: timeline (agents and steps), working memory, rule firings, proof trees, CSP explorer, optimiser diagnostics, decision record.
   - An "Explain this view" helper gives a static, course-linked description of each panel, citing the course concept (e.g. "Forward chaining — KR p95").
8. **Knowledge Base**
   - Rules table with category, version, firing stats and tests.
   - Rule detail shows YAML (read-only for investors) with its rationale.
   - Also: the semantic-net graph explorer, frame inspector, scripts viewer and releases.
9. **Governance Center**: per `docs/GOVERNANCE.md` §11.
10. **Data Sources**: provider cards (capabilities, health sparkline, rate budget, licence, attribution), ingest status per tier, DQ summary, reconciliation.
11. **Settings**: account; appearance (theme, density, colorblind palette); privacy (amount sharing with the LLM, data export/delete); Copilot (enable, model shown, daily budget); notifications.

## 6. User journeys (detailed flows)

### J1: Onboarding to first portfolio

> **Implemented (2026-12-03, ADR-037):** `/welcome` → `/register` (investor only, optional class code) → `/onboarding`: intro → goal → the backward-chaining profile questions one at a time (each with "why") → the result with its "Quantara policy assumption" thresholds → "How would you like to start?" with three paths: build it myself (`/portfolios/new`), start from a labelled example for this profile (`/portfolios/new?starter=N`, banner "Example starting point … not a recommendation"), or ask the Advisor (pre-filled question, never auto-sent). Progress is saved on the server after every step, so it resumes on any device; "Skip for now" is always available. The planned flow below remains the long-term design.

1. Sign up. A welcome screen states what Quantara is and is not (no advice, no execution).
2. **Profile consultation.**
   - IPA asks questions via backward chaining. Each question has a "why".
   - It ends with the tolerance class, the capacity class, the final class and an explanation.
   - Any contradiction is resolved inline.
3. **"Build my starting portfolio."**
   - Pick the candidate set (recommended core ETF set, editable).
   - ORCH runs a BUILD session. The progress view streams the steps: data check, risk, alternatives, CSP and ranking.
4. **Result.**
   - A recommended proposal with an explanation (Summary, Evidence, Why, Limitations) and alternatives on the frontier.
5. **Approve.**
   - The approval creates portfolio v1 and writes a decision record.
   - Success state: "Monitoring is on" with the schedule shown.

### J2: Improve an existing portfolio

1. Open the Workspace and go to the Risk tab. It shows two High findings: concentration and profile mismatch.
2. Click "Fix with optimizer". The Optimize tab is prefilled with the goal "improve, minimal change" and current constraints.
3. Compare the alternatives (minimal change vs utility-optimal). Toggle the frontier and the diff.
4. If the constraints are infeasible, an infeasibility card lists the conflicting constraints and offers relaxations as choices.
5. Approve the chosen alternative. This creates a version and a decision record.

### J3: Alert to review

1. A notification arrives: "Core Growth drifted 7.2pp from target; volatility now above your band."
2. The alert detail shows evidence and the triggering rule (MON-DRIFT-001), plus "Start review".
3. A `RebalancingReview` script session runs and produces a proposal.
4. The user approves or dismisses with a reason, then gives feedback (useful / not useful).

### J4: Evaluator deep-dive

1. Open a decision record in the Governance Center.
2. Go to the Inspector session timeline. Click the RSK step to see the conflict set, why NVDA's concentration rule won (salience), and the derived fact with evidence.
3. Open the CSP run. The explorer compares node, check and backtrack counters across the algorithms that were run (e.g. A1 vs A5), using the actual counters stored for that run.
4. View the optimiser diagnostics, where the sector cap is active.
5. Run chain verification, which shows OK.

## 7. Data visualization conventions

| Chart | Library | Conventions |
|---|---|---|
| Price and performance time series | Lightweight Charts | Rebased to 100 for comparisons; log-scale toggle for long ranges; drawdown pane under equity curves; crosshair shows date and all series values |
| Efficient frontier | ECharts scatter + line | x = volatility (annualised %), y = expected return estimate (annualised %, labelled "estimate"); points for current, alternatives, equal weight and assets (toggle); CML dashed with an assumptions tooltip; frontier band from the bootstrap (optional) |
| Allocation / exposure | Treemap (exposure) and sorted horizontal bars (weights, risk contributions) | **No pie charts** (hard to compare); asset-class color families |
| Correlation | Clustered heatmap, diverging palette, ordered by HRP | Cell values on hover/focus; legend fixed at −1..1 |
| Scenario impact | Waterfall by contributor | Totals emphasised; uncertainty band shown as an error bar |
| CSP search | Tree or icicle | Color legend for node status; counters summary above the chart |
| Semantic network | Force or hierarchical graph | Edge labels shown on hover; inheritance path highlight |

**Rules for all charts:**

- Every chart shows the as_of date and the method.
- Axes start at meaningful baselines; zero for bars.
- Units appear in axis titles.
- No dual y-axes, except for price with volume.

## 8. Number formatting

| Quantity | Format | Example |
|---|---|---|
| Price | Locale currency, 2 dp (≥ $1) or 4 dp (< $1); crypto adaptive | $412.38 |
| Percent (weights, returns) | 1 dp in tables, 2 dp in detail; explicit sign for changes | +3.4%, −12.80% |
| Ratios (Sharpe, beta) | 2 dp | 0.87 |
| Basis points | Integer + "bp" | +125 bp |
| Large amounts | Compact with full value in tooltip | $1.25M |
| Dates | ISO-like in tables (2026-11-27); friendly in prose (Nov 27, 2026); time with ET zone for market events | |

- Negative values use a true minus sign (U+2212).
- Missing values use an em dash (—) with a reason tooltip. Never 0.

## 9. States

| State | Pattern |
|---|---|
| Loading | Skeletons that match the layout (no spinners for content areas). Long jobs show a step progress list streamed via SSE ("Estimating covariance… Solving O2… Running CSP (A5)…"). |
| Empty | Explains what the area will show and offers the next action (e.g. "No portfolios yet — Build from your profile"). |
| Stale / cached | Amber badge plus a banner on aggregate views: "Some prices are stale (provider down since 14:02) — analytics use the last validated close." |
| Unavailable | The section shows the reason and what still works. No numbers. |
| Error | Plain-language title, what happened, what to do, and the trace id (copyable). Retry where it is safe. |
| Infeasible | A distinct, non-error tone: "These constraints cannot all be satisfied", followed by the conflict set and relaxations. |
| LLM off | The Copilot panel shows "Copilot unavailable" and links to the equivalent UI actions. Explanations use templates. |
| Replay | Persistent banner, and an altered favicon/title prefix "[REPLAY]". |

## 10. Accessibility

- **Target:** WCAG 2.2 AA.
- **Testing:** axe-core in Playwright on every route; manual screen-reader passes (NVDA on Windows) for journeys J1–J3.
- **Keyboard:** all interactions are operable by keyboard. The focus order follows the visual order. Skip links are provided.
- **Charts:** `aria-label` summaries and a "View data" table. The CSP tree and the graph have keyboard navigation and text alternatives.
- **Text:** content reflows to 400% zoom; minimum touch target 24px (44px on mobile primary actions).
- **Language:** English UI (v1). Bidirectional-safe layout tokens (logical CSS properties) so an Arabic localisation is possible later (Could).

## 11. Responsive behavior

Verified widths (browser emulation, light and dark): 360, 390, 430, 768, 1024, 1280, 1440, 1920, plus the collapsed sidebar at 1280–1920; `frontend/e2e/visual.spec.ts`, screenshots in `artifacts/ui_review/screenshots/`. No physical devices were tested.

*P0 deviation:* the icon rail covers 768–1279 instead of a separate top navigation at 768–1023. One collapsed navigation pattern for tablets is simpler, keeps every destination one tap away, and was verified at 1024 px. No horizontal page overflow is allowed at any width; the e2e accessibility helper asserts this.

| Breakpoint | Layout |
|---|---|
| ≥ 1280 | Sidebar + content + optional right rail |
| 768–1279 | Collapsed sidebar (icon rail with tooltips) + content; right rail overlays; tables gain horizontal scroll with a sticky first column |
| < 768 | Bottom tab bar (Home, Markets, Portfolios, Advisor, Profile; Lab links in the account menu for staff); stacked panels; complex editors (constraints, CSP explorer) become read-only summaries with a "best on larger screens" note |

## 12. Content and voice

- **Voice:** plain, precise and calm. Lead with the conclusion, then the evidence.
- **Avoid:** hype ("AI-powered magic"), certainty about the future, and the words "safe", "guaranteed" and "risk-free asset". The defined term "risk-free rate" is allowed.
- **Glossary tooltips:** cover technical terms (Sharpe, CVaR, frontier) with a one-line definition and a "Learn more" link to an in-app explainer.

## 13. Final refinements (2026-12-03, ADR-040 addendum)
- **Theme.** Light is the default for new accounts and signed-out visitors; the OS setting is followed only when "System" is chosen. The choice lives in Settings only (not the account menu) and is saved to the account.
- **Brand on the frame.** On navy or dark surfaces the compass and the wordmark are white; on light surfaces the compass is royal blue and the wordmark is ink. Text accents on navy use `frame-accent` (a lightened royal blue). Gold (`brass`) is no longer used for the logo, navigation, headings or primary buttons; primary buttons on navy are white with navy text.
- **Welcome.** The navy hero fills the first screen (`svh`). On desktop the engraving fades into the frame at its edges. On phones a faint compass replaces the engraving, and the paper sheet rises over the frame with the app's rounded corner.
- **Sign-in pages.** The cover shows the wordmark and subtitle only, with no second compass. On phones the form sits near the top, under the navy band.
- **Market status.** Shows only "US market open" (green dot) or "US market closed" (grey dot). The schedule stays in the tooltip, and the exchange-calendar logic is unchanged.
- **Price charts.**
  - A readout above the plot shows the date, price and change for the point being touched (otherwise the latest close); no tooltip covers the line.
  - Prices are on the right edge, gridlines are hairlines, and a dotted line marks the starting level.
  - On phones the height follows the width (about 3:5).
  - Horizontal drags scrub and vertical swipes scroll the page (`touch-action: pan-y`); the crosshair disappears when the finger lifts.
  - The time-range control is an equal-width segmented row that fits at 360 px.
  - Swipeable chip rows hide their scrollbar (`scrollbar-none`).
