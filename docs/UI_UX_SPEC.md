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

> **Shipped design system (2026-12-03).** §2.0 records what is implemented in `frontend/src/styles.css`; it supersedes the graphite values in §2.1–2.5, which are kept as the original plan.

### 2.0 Implemented: "Ledger and Portico"

Art direction: an engraved financial ledger. Warm parchment in light, midnight navy in dark, one ultramarine accent, editorial serif headings, engraved artwork used sparingly (welcome, empty states, the advisor's first screen). No gradients on data, no decorative charts.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | #F4EFE3 | #0D1533 | Page background |
| `--surface` / `--surface-2` | #FCFAF4 / #EEE8DA | #131D42 / #1A2550 | Panels / insets |
| `--border` / `--border-strong` | #DDD6C6 / #7D8194 | #2B3768 / #6F7CAD | Hairlines / controls |
| `--text` / `--text-muted` / `--text-subtle` | #121A33 / #3B4157 / #5C6071 | #F4EFE3 / #C9D1EC / #A9B3D8 | Text levels (all pass WCAG AA on `--surface`, axe-checked in e2e) |
| `--accent` / `--accent-hover` / `--accent-fg` | #2440A8 / #172A80 / #FAF7EF | #A3B5F2 / #BECBF6 / #0E1A52 | Actions, links, focus |
| `--positive` / `--negative` / `--warning` / `--info` | #0E6E38 / #B42318 / #8F4E00 / #2F5DA8 | #74D19C / #FF9584 / #F5C451 / #93B2F5 | Status, always with a sign or word |
| `--replay` | #6B3FA0 | #C6A8F5 | Replay watermark |
| `--seg-1…6`, `--ac-*` | see `styles.css` | see `styles.css` | Chart series and asset classes |

- **Type:** Instrument Serif (headings, display), Instrument Sans (UI, variable 400–700), IBM Plex Mono (symbols, numbers in tables); tabular numerals for figures. Self-hosted WOFF2, `font-display: swap`.
- **Motion:** `--ease-out` cubic-bezier(0.22, 1, 0.36, 1), `--dur-fast` 120 ms, `--dur-base` 200 ms, `--dur-slow` 320 ms; utilities `animate-rise` (6 px fade-up for page sections) and `animate-sheet` (bottom sheets). Financial values never animate. `prefers-reduced-motion` removes all of it.
- **Icons:** Lucide for actions; custom navigation marks in `components/brand/nav-icons.tsx` (portico for Home, allocation ring for Portfolios, compass bubble for Advisor) drawn on the same 24 px grid and 1.5 px stroke.
- **Theme:** `system` by default; the choice is saved to the account and follows the user to every device; the browser keeps a copy only to paint the first frame correctly.
- **Mobile:** bottom tabs Home, Markets, Portfolios, Advisor, Profile with an active bar; hidden while typing in the advisor; safe-area insets; `100dvh`; inputs at least 16 px on touch screens so iOS does not zoom; bottom tabs are at least 56 px tall.
- **Installable app:** manifest, maskable icon, theme colours per scheme, offline page (ADR-038).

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
