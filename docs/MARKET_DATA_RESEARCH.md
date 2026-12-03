# Market Data Research & Integration Strategy

**Verification date:** 2026-11-30. Each claim is tagged:
- **[V]** verified on the provider's official page at that date. The URL is cited.
- **[S]** from search results or third parties only; not verified.
- **[U]** unknown or not stated; to be verified in a P0 spike.

Free-plan terms change often. Re-verify before P1 ingestion and before any demo.

---

## 1. Requirements recap

| Need | Used for | Freshness need |
|---|---|---|
| Daily adjusted OHLCV, US stocks and ETFs | All analytics (ADR-015) | End of day |
| Long history (≥ 2007) | Crisis scenarios (2008), walk-forward backtests | End of day |
| Live or delayed quotes | Display, mark-to-market | Live where available |
| Corporate actions (splits, dividends) | Adjustment validation, total return | End of day |
| Asset metadata (name, exchange, type, sector) | Universe, screening, exposure | Daily or weekly |
| Fundamentals | Asset detail, screening | Quarterly |
| Risk-free rate and yield curve | Sharpe, CML, rate scenarios | Daily |
| Crypto (BTC, ETH) | Asset coverage, scenarios | 24/7 |
| Gold and commodities | Asset coverage | End of day (via ETFs) |
| Benchmark indices | Comparison | End of day |

---

## 2. Provider evaluation

### 2.1 Alpaca Markets (recommended primary)

Sources:
- https://docs.alpaca.markets/docs/about-market-data-api
- https://docs.alpaca.markets/docs/market-data-faq
- https://docs.alpaca.markets/docs/historical-stock-data-1

**Basic (free) plan:**
- **[V] Equities feed:** IEX only for real-time, described as "for equities only the IEX exchange". IEX is "the only feed that can be used without a subscription".
- **[V] Historical data:** equities history "Since 2016". "Historical API calls: 200 / min".
- **[V] SIP restriction:** SIP data for the latest 15 minutes is blocked on free. The `end` parameter must be ≥ 15 minutes old to query SIP without a subscription.
- **[V] WebSocket:** 30 symbols.
- **[V] Batch requests:** multi-symbol `symbols=` parameter on bars, trades and latest endpoints. The per-request symbol cap is [U].
- **[V] Crypto:** historical crypto data needs no authentication. Crypto data comes from Alpaca's own exchange. BTC/ETH symbol coverage and history depth are [U].
- **[V] Keys:** obtained from the web dashboard. Basic is the default for Paper and Live accounts, so a paper account should suffice.
- **[V] Coverage:** "US Stocks & ETFs". Index levels (SPX) are not stated [U].
- **[U]** `adjustment` parameter values (raw/split/dividend/all) and the corporate-actions endpoint are not stated on these pages. P0 spike.
- **[U]** Redistribution and display terms were not found on these pages. Read the Market Data Agreement in P0.

**Paid upgrade:**
- **[V]** Algo Trader Plus, $99/month: SIP real-time on all US exchanges, unlimited WebSocket symbols, no 15-minute restriction, 10,000 historical calls/min.

**Assessment:**
- Best free combination of batch daily bars, a real-time stream, and asset metadata.
- The limitation is history beginning in 2016, which excludes the 2008 crisis.
- **Main open risk (R1).** It is unknown whether free bars are dividend-adjusted and whether dividends can be fetched. If neither is available, Alpaca supplies only `split_only` (price-return) series. ADR-030 defines the fallback; spike 1 in §10 decides which branch applies.

### 2.2 Tiingo (recommended complementary: long history)

Sources:
- https://www.tiingo.com/about/pricing
- https://www.tiingo.com/documentation/end-of-day

**Starter (free) plan:**
- **[V] Limits:** 500 unique symbols per month, 50 requests per hour, 1,000 requests per day, 1 GB bandwidth per month.
- **[V] History:** "30+ Years" of price history.
- **[V] Adjustment:** "Both raw prices and adjusted prices are available", following the CRSP methodology. Fields include `adjOpen`/`adjClose`/`divCash`/`splitFactor`.
- **[V] EOD timing:** "Most US Equity prices are available at 5:30 PM EST."
- **[V] Fundamentals:** an add-on, not included in Starter.
- **[V] Licence:** "Internal Use Only": "you may only use the data for your own personal use and you may not display or share the data with another person or organization."
- **[U]** Starter's real-time IEX and crypto inclusion could not be extracted.

**Paid upgrades:**
- **[V] Power:** $30/month (about 110,654 unique symbols/month, 10k requests/hour, 100k requests/day).
- **[V] Business:** $50/month for internal commercial use.

**Assessment:**
- Ideal for 30-year adjusted history of the core ETF universe (about 40 priced ETF symbols, well under 500 per month).
- **Quota budget (ADR-030, Policy).**
  - Tier C ETFs take about 40 unique symbols per month.
  - Up to 400 more go to Tier S and X instruments that are in use (held, then candidate, then watchlist).
  - At least 40 stay in reserve.
  - The quota cannot cover all of Tier S every month. A one-off backfill of 500 symbols takes about 10 hours at 50 requests per hour, because there are no batch requests.
- Also useful for cross-provider reconciliation.
- Licensing is personal or internal, so the classroom demo is the team's own internal academic use. Flag this to the instructor if public display is a concern.

### 2.3 FRED (Federal Reserve Bank of St. Louis): rates and macro

Sources:
- https://fred.stlouisfed.org/docs/api/fred/
- https://fred.stlouisfed.org/docs/api/terms_of_use.html
- https://fred.stlouisfed.org/docs/api/fred/series_observations.html

**Access and terms:**
- **[V] API key:** required (32 characters, lowercase alphanumeric).
- **[V] Rate limit:** FRED reserves the right to limit, but no numeric limit is stated. Third parties cite 120 requests/min [S].
- **[V] Attribution notice required:** *"This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis."* If serving other users, link to the Terms.
- **[V] Third-party series:** need the owner's permission for non-personal use. Copyrighted series are flagged in the series notes.

**Endpoint behaviour:**
- **[V]** `series/observations` supports realtime/vintage (`realtime_start`, `output_type`, `vintage_dates`), frequency aggregation, `units` transforms, and `limit` ≤ 100,000.

**Series:**
- **[V]** DGS3MO (3-Month CMT, investment basis), DTB3 (3-Month T-Bill, discount basis), and DGS10 are daily (H.15), with latest observations dated 2026-11-25.
- **[V]** The LBMA gold price was removed from FRED after 31 January 2022 (IBA data removal notice). Use gold ETFs instead.
- **[U]** Index level series SP500, NASDAQ100 and DJIA: availability, history depth and copyright restrictions. P0 spike.

**Decision:**
- Risk-free rate is **DGS3MO**: investment basis is comparable to a bond-equivalent yield. DTB3 is documented as an alternative.
- Daily rate is `r_f,d = (1 + y/100)^(1/252) − 1`. Conventions are in `docs/FINANCIAL_MODELS.md` §2.4.

### 2.4 SEC EDGAR: fundamentals and identifiers

Sources:
- https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- https://www.sec.gov/os/webmaster-faq#developers

**Access rules:**
- **[V]** No API key.
- **[V]** Maximum 10 requests per second.
- **[V]** A declared User-Agent is required, for example "Sample Company Name AdminContact@...". Quantara will use a generic, configurable app name plus a contact address supplied by the operator. No personal data is hard-coded.

**Endpoints:**
- **[V] Submissions:** `data.sec.gov/submissions/CIK##########.json`, covering names, exchanges and tickers.
- **[V] XBRL:** `companyfacts`, `companyconcept` and `frames`.
- **[V] Bulk files:** `companyfacts.zip` and `submissions.zip` are rebuilt nightly.
- **[V]** `company_tickers.json` gives the ticker/CIK/name mapping, but "do not guarantee accuracy or scope".
- **[V]** No CORS, so access is server-side only (which is required anyway).
- **[U]** The SIC code field in submissions JSON is expected but not stated on the page. P0 spike.

**Assessment:** Authoritative, public-domain fundamentals. XBRL normalisation (tag selection, fiscal periods) is non-trivial, so scope it to a small set of metrics:
- revenue
- net income
- total assets
- total liabilities
- shareholders' equity
- operating cash flow
- shares outstanding

### 2.5 CoinGecko: crypto fallback

- The official pages (https://www.coingecko.com/en/api/pricing, https://docs.coingecko.com) failed to load with a TLS certificate error during verification.
- **[S]** Demo plan: about 10,000 credits per month, rate limit 30–100 per minute (sources conflict), 1–2 years of daily history (sources conflict), attribution required.
- **Decision:** Provisional fallback for BTC/ETH spot. Verify in P0.

### 2.6 Massive (formerly Polygon.io)

- Sources: https://massive.com/pricing, https://massive.com/docs
- **[V]** Stocks Advanced costs $199/month, is "Individual use only", and includes real-time data, 20+ years of history and websockets.
- **[V]** Financials & Ratios costs $29/month.
- **[V]** Endpoints exist for splits, dividends, tickers and financials.
- **[V]** "U.S. stock market data regulations allow us to provide the full U.S. feed... to non-industry professionals for personal use."
- **[S]** Free Basic: 5 calls/min, 2 years of history, end-of-day data.
- **Assessment:** Not used. A strong premium upgrade path because of its corporate actions and fundamentals.

### 2.7 Twelve Data

- Source: https://twelvedata.com/pricing.md
- **[V]** Basic: 8 credits/min, 800/day, "Real-time US equities and ETFs".
- **[V]** WebSocket is "8 trial" only.
- **[V]** No splits, dividends or fundamentals on Basic.
- **[V]** "not licensed for commercial use"; "Internal non-display usage".
- **[V]** Grow costs $29/month.
- **Assessment:** Rejected. 800 requests/day cannot cover the universe, and the licence is internal non-display.

### 2.8 Alpha Vantage

- Sources: https://www.alphavantage.co/premium/, https://www.alphavantage.co/support/, https://www.alphavantage.co/documentation/
- **[V]** Free: 25 requests/day.
- **[V]** `TIME_SERIES_DAILY_ADJUSTED` is "a premium API function".
- **[V]** `outputsize=full` is premium.
- **[V]** Realtime and 15-minute delayed data are premium.
- **[V]** $49.99/month buys 75 requests/min.
- **Assessment:** Rejected.

### 2.9 Finnhub

- https://finnhub.io/pricing returned no content during verification.
- **[S]** Free: 60 calls/min; stock candles are premium (HTTP 403 on free); WebSocket for 50 symbols; personal use.
- **Assessment:** Rejected as a history source. Could supply metadata or news (Won't, for now).

### 2.10 Nasdaq Data Link and other sources

| Source | Status | Assessment |
|---|---|---|
| Nasdaq Data Link | Not yet researched [U] | P0 task. Most US equity datasets are premium [S]. |
| Yahoo Finance / yfinance | Unofficial scraping | ToS and reliability risk. **Rejected** for all production paths. May never be used as a silent fallback. |
| Stooq | Not researched [U] | Not planned. |

### 2.11 Market calendars

- `exchange_calendars` (MIC `XNYS`) or `pandas_market_calendars` (`NYSE`). Both are community-maintained [S].
- **Decision:** use `exchange_calendars`.
- Cross-check yearly against the published NYSE holiday schedule (unit test on known holidays and early closes).

---

## 3. Comparison matrix (free tiers)

| Capability | Alpaca | Tiingo | FRED | EDGAR | CoinGecko | Twelve Data | Alpha Vantage | Massive |
|---|---|---|---|---|---|---|---|---|
| US stock/ETF daily history | 2016+ [V] | 30y+ [V] | — | — | — | limited [V] | compact only [V] | 2y [S] |
| Adjusted prices | [U] | yes [V] | — | — | — | — | premium [V] | — |
| Live stream | IEX, 30 symbols [V] | [U] | — | — | — | trial [V] | — | — |
| Batch requests | yes [V] | no [V] | — | bulk zip [V] | [S] | yes [V] | — | [S] |
| Rate limit | 200/min [V] | 1k/day [V] | not stated [V] | 10/s [V] | 30–100/min [S] | 800/day [V] | 25/day [V] | 5/min [S] |
| Crypto | yes [V] | [U] | — | — | yes [S] | yes [V] | partial [V] | — |
| Fundamentals | — | add-on [V] | — | XBRL [V] | — | no [V] | [U] | paid [V] |
| Licence | not found [U] | internal use [V] | attribution [V] | public | attribution [S] | internal non-display [V] | contact sales [V] | individual [V] |

---

## 4. Recommendation

| Role | Provider | Fallback |
|---|---|---|
| Daily bars, S&P 500 and Tier X (2016+) | Alpaca | Tiingo (≤ 500 symbols/month) |
| Long-history daily bars, core ETFs (pre-2016) | Tiingo | none: scenario marked `UNAVAILABLE` for that window |
| Live quotes (display) | Alpaca IEX WebSocket | Alpaca latest-trade REST (IEX), then last close (`MARKET_CLOSED`/`STALE`) |
| Crypto spot (BTC, ETH) | Alpaca crypto [U] | CoinGecko [S], then Tiingo crypto [U] |
| Corporate actions | Alpaca [U] | Tiingo `divCash`/`splitFactor` [V] |
| Total-return basis (ADR-030) | Tier C: Tiingo adjusted [V]. Tier S/X: Alpaca `split_dividend` or reconstructed from Alpaca dividends [U] | Tiingo for in-use instruments within quota, otherwise `split_only`, labelled "Price return" |
| Risk-free rate, yields | FRED DGS3MO, DGS1, DGS2, DGS5, DGS10, DGS30 | DTB3 |
| Index levels | FRED SP500/NASDAQ100/DJIA [U] | none: show the ETF proxy only |
| Fundamentals | SEC EDGAR XBRL | none |
| Asset metadata | Alpaca assets + EDGAR + iShares IVV holdings (sector) | SEC SIC mapping |
| ETF look-through holdings | Issuer holdings files (iShares, SPDR) for selected ETFs only | none: overlap analysis marked unavailable |

**Paid upgrades** (each needs explicit user approval; none is required for the core):

1. **Tiingo Power, $30/month.**
   - Gains: 30-year history for every S&P 500 constituent, which makes stock-level crisis scenarios and pre-2016 walk-forward possible.
   - Limits: still EOD-only, still internal use, and still survivorship-biased because it covers current constituents only.
2. **Alpaca Algo Trader Plus, $99/month.**
   - Gains: consolidated SIP real-time quotes and unlimited symbols, so live prices match the consolidated tape.
   - Limits: no analytic benefit (ADR-015), and the monthly cost.
3. **Massive Stocks Advanced, $199/month.**
   - Gains: unified real-time data, 20+ years of history, corporate actions and fundamentals.
   - Limits: "individual use only", and not justified for the core.

---

## 5. Provider-independent abstraction

```python
class ProviderCapabilities(BaseModel):
    provider_id: str
    instrument_types: set[InstrumentType]          # EQUITY, ETF, CRYPTO_SPOT, INDEX, RATE
    daily_bars: bool; history_start: date | None
    adjusted: Literal["none", "split", "split_dividend"]
    live_stream: Literal["none", "iex", "sip", "crypto"]; max_stream_symbols: int | None
    batch_max_symbols: int | None
    rate_limit: RateLimitSpec                      # token buckets: per_second/minute/hour/day/month_unique_symbols
    licence: LicenceSpec                           # internal_only, attribution_text, redistribution_allowed

class MarketDataProvider(Protocol):
    capabilities: ProviderCapabilities
    async def get_daily_bars(self, symbols: list[str], start: date, end: date,
                             adjustment: Adjustment) -> BarsResult: ...
    async def get_latest(self, symbols: list[str]) -> QuotesResult: ...
    async def stream(self, symbols: list[str]) -> AsyncIterator[QuoteEvent]: ...
    async def get_corporate_actions(self, symbols: list[str], start: date, end: date) -> ActionsResult: ...
    async def list_assets(self) -> AssetsResult: ...
    async def health(self) -> ProviderHealth: ...
```

**Results and routing:**
- Every `*Result` carries `provenance`: provider_id, endpoint, request_id, fetched_at, as_of, adjustment, licence_tag.
- Every result also carries `warnings`.
- A `ProviderRouter` (owned by `MDA`) selects a provider per request using:
  - capabilities
  - health
  - remaining rate budget
  - user/feature preference

**Supporting components:**
- **`RateLimiter`:** persistent token buckets in Postgres, so they survive restarts. Tiingo's unique-symbol monthly budget is tracked explicitly.
- **`Cache`:** daily bars are immutable once the session is closed and validated. They are stored permanently in `price_bar_daily` and fetched incrementally. Quotes are held in an in-memory LRU with a TTL.
- **Upstream stream manager:** a singleton duty (ADR-029), so it runs only on the instance holding the lock. Alpaca's concurrent-connection limit on the free plan is [U]. It keeps one Alpaca WebSocket connection, with subscriptions chosen as a least-recently-used set of at most 30 symbols. Visible quotes and watchlist symbols have priority. Fan-out to browsers is via SSE (ADR-020).
- **Upgrade path:** adding a premium provider means a new adapter class plus capability declaration. No caller changes are needed.

## 6. Freshness and labelling model

| State | Meaning | Visual |
|---|---|---|
| `LIVE` | Streamed tick ≤ 15 s old during the session (IEX single venue) | Pulsing dot, "Live · IEX" |
| `DELAYED` | Provider-declared delay (e.g. SIP ≥ 15 min) | "Delayed 15m" |
| `END_OF_DAY` | Official daily close for the latest completed session | "Close · Nov 27" |
| `MARKET_CLOSED` | Market closed; showing last close | "Market closed" |
| `STALE` | Older than expected for the market state (e.g. no update for more than 2 minutes during the session, or a missing EOD after 18:30 ET) | The value's own close date ("close of Dec 1"); a plain note beside the analysis only when material (see below) |
| `CACHED` | Served from cache because the provider failed | Badge with "as of" and age |
| `UNAVAILABLE` | No valid data | Em dash plus reason; never a number |
| `REPLAY` | Deterministic historical replay mode | Persistent watermark banner, "Replay: data as of <date>" |

Rules:
1. Every displayed value carries `{value, as_of, state, source}`.
2. Analytics record the dataset snapshot ID they used.
3. Fabricated or synthetic data is never substituted.
4. Cross-provider substitution, for example falling back from Alpaca to Tiingo, is allowed only for the same instrument and adjustment basis, and it is labelled with the actual source.
5. **Materiality (ADR-040).** A `STALE` price is *material* when it is at least `general.stale_material_sessions` completed sessions behind (2, in `knowledge/policies/risk_limits.yaml` 1.4.0, a Quantara policy assumption). Only material delays raise the risk rule RSK-DQ-003 and the monitor's stale-price alert. Those alerts close themselves (`resolved`) once prices catch up. A delay of one session is still dated, never shown as current, but it is not raised as a warning.

**Root cause found 2026-12-03, and the fix.** After the close, daily-bar requests to Alpaca with `end` set to today's date returned HTTP 403: *"subscription does not permit querying recent SIP data"*. The free plan blocks SIP data from the last 15 minutes, and a date-only `end` runs to the end of that day. Every equity and ETF therefore stayed one session behind each evening and showed as stale.

`providers.alpaca_stock_end` now caps `end` at 16 minutes before the current time whenever the requested day reaches into that window, and keeps a plain date otherwise. Covered by `tests/test_market_data.py::test_alpaca_stock_end_stays_outside_the_blocked_recent_window`; verified against the live API on 2026-12-03, when the 2026-12-02 closes ingested.

## 7. Data validation (L1 quality gates)

| Check | Rule | Action on failure |
|---|---|---|
| Calendar alignment | Bars only on XNYS sessions (equities); continuous for crypto | Drop the extra bar and log it; mark the gap |
| Missing sessions | Gaps over 1 session inside the range | Mark the gap; fill with no value; metrics require a coverage ratio of at least 95% (policy) |
| OHLC consistency | low ≤ min(open, close) ≤ max(open, close) ≤ high; volume ≥ 0; price > 0 | Quarantine the bar |
| Outlier return | \|r\| > 40% (equity/ETF) or > 60% (crypto), with no corporate action that day | Flag for review; exclude from estimation until resolved |
| Adjustment sanity | Adjusted vs raw ratio steps only on corporate-action dates | Flag |
| Cross-provider reconciliation | Alpaca vs Tiingo adjusted close: median abs. diff ≤ 0.1%; daily return corr ≥ 0.999 on overlap | Report in the Data Sources page; investigate |
| Staleness | Latest EOD bar date equals the previous session after 18:30 ET | `STALE` state; meta-rule MR-DQ-01 suppresses conclusions (`docs/INTELLIGENCE_DESIGN.md` §3.4) |
| Identifier changes | Ticker changes and delistings | Track via EDGAR/CIK; no silent remap |

Validation results are stored in `data_quality_check` and shown in the Governance Center and on the Data Sources page.

## 8. Missing data and failure recovery

- Provider timeouts and 5xx errors are retried with exponential backoff and jitter, at most 3 attempts. A circuit breaker opens after 5 consecutive failures for 60 s.
- HTTP 429 honours `Retry-After` and lowers the budget.
- Analytics on incomplete data either:
  - (a) shrink the estimation window to the common available window, disclosing the window, or
  - (b) exclude the asset with an explicit reason.

  The choice between them is never silent.
- When an asset's history is shorter than the requested window (e.g. IBIT since January 2024):
  - Do not backfill with a proxy for estimation by default.
  - Optionally, the user can enable a labelled proxy series (BTC spot for IBIT) with a disclosure.

## 9. Asset universe

| Tier | Contents | Approx. size | Data |
|---|---|---|---|
| C: Core | **Broad and size:** SPY, IVV, VOO, VTI, QQQ, DIA, IWM. **Sectors:** the 11 Select Sector SPDRs (XLK, XLF, XLV, XLY, XLP, XLE, XLI, XLB, XLU, XLRE, XLC). **Treasuries and cash-like:** SGOV, BIL, SHY, IEI, IEF, TLT, GOVT, TIP. **Aggregate and corporate bonds:** AGG, BND, LQD, HYG. **Gold:** GLD, IAU. **Commodities:** DBC/PDBC. **Crypto ETFs:** IBIT, ETHA. **Crypto spot:** BTC, ETH. **Benchmarks:** SPX, NDX, DJI (INDEX). **Cash:** CASH (synthetic, rf). **Optional international diversifiers:** VEA, VWO (Could). | ~60 | Alpaca (2016+), Tiingo (long history) |
| S: S&P 500 | Current constituents from the iShares IVV holdings file (equity rows only) | ~503 | Alpaca daily bars (2016+) |
| X: Extended | Any Alpaca-tradable US equity or ETF, ingested on demand | Unbounded | Alpaca, lazily |

**Instrument model:**
- Fields:
  - `type`
  - `investable`
  - `tracks` (index)
  - `asset_class` (equity, fixed_income, commodity, crypto, cash, real_estate)
  - `sector` (equities and sector ETFs)
  - `inception_date`
  - `currency=USD`
  - `exchange`
  - `cik` (equities)
- Algorithms operate on bounded candidate sets (optimiser ≤ ~60 instruments, CSP ≤ ~25). They never touch the whole universe at once.

## 10. P0 verification spikes (blocking before P1 gate)

1. **Alpaca:**
   - **Total-return basis (R1; blocks the P1 gate).** Use the sample in the decision tree below. The spike records which branch applies, in ADR-030, and the reconciliation numbers.

     | Spike finding | Branch (ADR-030 item 2) | Tier S/X basis |
     |---|---|---|
     | Free bars with `adjustment=all` (or equivalent) are dividend-adjusted and reconcile with Tiingo | 1 | `split_dividend` from Alpaca |
     | Bars are split-adjusted only, but free-plan corporate actions include cash dividends with ex-dates | 2 | `reconstructed` from Alpaca dividends |
     | Neither | 3, then 4 | Tiingo for in-use instruments within quota; `split_only` otherwise. Present Tiingo Power ($30/month) to the user as an option. |

     **Spike sample:**
     - 5 dividend payers: for example JNJ, KO, XOM, a REIT, and a high-yield bond ETF (HYG).
     - 1 stock with a split since 2016: for example NVDA or AAPL.
     - 1 non-payer.
     - Compare Alpaca against Tiingo adjusted closes over the overlap. Acceptance is a median absolute difference ≤ 0.1% and a daily-return correlation ≥ 0.999.
   - Corporate-actions endpoint: free-plan availability, dividend fields and history depth.
   - Concurrent WebSocket connection limit on the free plan (relevant to ADR-029).
   - Batch symbol cap.
   - IEX latest-trade on the free plan.
   - Crypto symbols and history depth.
   - Market Data Agreement terms.
2. **Tiingo:** confirm free-plan crypto and IEX availability, and the exact unique-symbol accounting.
3. **FRED:** SP500/NASDAQ100/DJIA series availability, history and copyright notes.
4. **SEC:** submissions JSON contains `sic` and `sicDescription`; `company_tickers_exchange.json` availability.
5. **CoinGecko:** current Demo-plan limits and attribution text from the official page.
6. **iShares IVV holdings:** download URL, column schema (including "Sector") and terms of use.
7. **Nasdaq Data Link:** free datasets relevant to US equities or indices.
8. **Licensing summary:** a one-page table for the instructor, stating that the demo uses free data for internal academic use.

Each spike writes its result into this document, upgrading [U]/[S] tags to [V] with a date, or changes the recommendation via an ADR.

### 10.1 P0 results (2026-11-30, credential-free spikes)

Full evidence, sources and method: `experiments/spikes/P0_SPIKE_RESULTS.md`. Reproduce with `uv run --project backend python experiments/spikes/public_spikes.py`. The provider registry (`backend/src/quantara/data/registry.py`) carries the updated tags, and the Data Sources page shows them.

| Item | Outcome | Tag now |
|---|---|---|
| SEC `sic`/`sicDescription`; `company_tickers_exchange.json` | Present (AAPL: 3571 "Electronic Computers"); 10,400 tickers with exchange | [V] |
| FRED SP500 / DJIA / NASDAQ100 | Available keyless via `fredgraph.csv`. SP500 and DJIA cover a **rolling 10 years** and carry an S&P DJI "reproduction prohibited without permission" notice. NASDAQ100 runs from 1986. Benchmarks for computation use tracking ETFs; index levels are display-only in private use with the notice (finding F-07). | [V] |
| `exchange_calendars` vs NYSE | Holidays and early closes match exactly for 2026–2028 | [V] |
| iShares IVV holdings | CSV with a `Sector` column; 505 equities across 11 sectors; personal, non-commercial use only | [V] |
| CoinGecko Demo | 100/min, 10k credits/month, 1-year history, attribution required, key required | [V] |
| Alpaca `adjustment` values | `raw/split/dividend/spin-off/all`; `all` documented to include cash dividends | [V] docs; free-plan behaviour [U] |
| Alpaca corporate actions | `/v1/corporate-actions` returns `cash_dividends` (rate, ex_date, …); free-plan access not stated | [V] shape; [U] free plan |
| Alpaca WebSocket connections | 1 connection per endpoint per user without a subscription (406 when exceeded); consistent with ADR-029 | [V] |
| Alpaca crypto history | Keyless; daily BTC/USD from 2021-01-01 | [V] |
| Alpaca batch cap; Market Data MSA terms | Not stated / PDF not yet reviewed | [U] |
| Tiingo Starter | Limits and "internal use only" licence confirmed; crypto/IEX inclusion not legible | [V]/[U] |
| Nasdaq Data Link | Not readable; not required by the plan | [U] |
| CVXPY + Clarabel | Wheels and correct solves on Windows, Python 3.12.10 and 3.14.4 | [V] |

**ADR-030 branch: still open.** The R1 reconciliation needs the user's free Alpaca and Tiingo keys. It remains the blocking item for the P1 gate.

### 10.2 R1 result (2026-12-01, with the user's free Alpaca and Tiingo keys)

**Resolved by ADR-032.** Alpaca `adjustment=all` (SIP) is accepted as total return from **2021-01-04**:
- In 12 of 13 sampled series, median |close difference| is ≤ 0.02% and daily-return correlation ≥ 0.99988.
- O fails at correlation 0.9976 because of the 2021 spin-off.

The **full window fails** because Alpaca's adjusted bars disagree with Tiingo on 9–19 March 2020 (SPY 2020-03-12: −6.93% vs −9.57%). Pre-2021 Alpaca bars are therefore not used.

Daily updates use Alpaca's batch endpoint, chained at the overlap day. Alpaca's adjusted closes are rounded to the cent, which limits single-day return precision to about ±0.5¢ / price.

Evidence:
- `experiments/recon_alpaca_tiingo.py`
- `artifacts/experiments/recon_alpaca_tiingo.json`

State after the 2026-12-01 load:
- 540 of 540 priced instruments: 501 S&P 500 constituents plus the curated ETFs, crypto and REITs.
- All current to the 2026-11-30 session.
- 851k daily bars.
- DGS3MO, DGS2 and DGS10 loaded from FRED's keyless CSV.

S&P 500 reference data (`backend/knowledge/reference/sp500.json`, built by `scripts/build_sp500_reference.py`):
- **Index weights:** the State Street SPY holdings file, as of 2026-11-27.
- **Names, GICS sector and sub-industry, headquarters and CIK:** Wikipedia's "List of S&P 500 companies" (CC BY-SA).
- **Licensing:** GICS is MSCI/S&P property (ADR-013); it is shown for private academic use with that ownership disclosed.

"Largest companies" ranks by S&P 500 weight, labelled as such. Quantara has no licensed market-capitalisation feed and does not display or estimate market cap.
