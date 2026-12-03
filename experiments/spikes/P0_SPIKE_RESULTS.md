# P0 verification spikes: results (2026-11-30)

Scope: the spikes in `docs/MARKET_DATA_RESEARCH.md` §10 and `docs/IMPLEMENTATION_ROADMAP.md` P0 that need **no credentials**. Spikes that need a key are listed under "Blocked" with exactly what is needed.

How evidence was gathered:
- **Scripted:** `public_spikes.py` and `cvxpy_spike.py` in this folder. Raw responses are stored in `raw/`, which is gitignored because provider data may carry licence terms.
- **Read:** official documentation pages, URLs cited inline.

Tags: **[V]** observed directly or quoted from the official page on this date; **[U]** still unknown.

## 1. Results

| # | Spike | Result | Tag |
|---|---|---|---|
| 1 | **SEC EDGAR** `sic` / `sicDescription` | `data.sec.gov/submissions/CIK0000320193.json` returns `sic: "3571"`, `sicDescription: "Electronic Computers"` (HTTP 200, generic declared User-Agent). | [V] |
| 2 | **SEC** `company_tickers_exchange.json` | HTTP 200. Fields `cik, name, ticker, exchange`; 10,400 rows (Nasdaq 4,353; NYSE 3,258; OTC 2,574; CBOE 44; none 157). | [V] |
| 3 | **FRED index series** (public `fredgraph.csv`, no key) | **SP500:** 2016-11-28 → 2026-11-25, 2,608 rows, 95 blanks. **DJIA:** 2016-11-28 → 2026-11-27. **NASDAQ100:** 1986-01-02 → 2026-11-27. SP500 and DJIA cover a **rolling 10 years only**. Their series pages carry *"Copyright © 2016, S&P Dow Jones Indices LLC. All rights reserved. Reproduction of S&P 500 in any form is prohibited except with the prior written permission of S&P Dow Jones Indices LLC"*. NASDAQ100 carries a NASDAQ OMX copyright line. DGS3MO runs from 1981-09-01 with no third-party notice. | [V] |
| 4 | **Market calendar**: `exchange_calendars` 4.13.4 vs NYSE | Full-day holidays **and** early closes match NYSE's published list exactly for 2026, 2027 and 2028 (https://www.nyse.com/markets/hours-calendars). 2028 has no New Year's holiday (Saturday). Early closes: 2026-11-27, 2026-12-24, 2027-11-26, 2028-07-03, 2028-11-24. | [V] |
| 5 | **iShares IVV holdings** | `…/ishares-core-s-p-500-etf/latest-holdings.csv` returns HTTP 200: a 9-line preamble ("Fund Holdings as of, Nov 27, 2026"), then the header `Ticker, Name, Type, Sector, Asset Class, Market Value, …, Market Weight, Notional Weight`. 509 rows, of which 505 equities across 11 sectors (GICS sector names; "Communication" for Communication Services). The file trailer and BlackRock's terms (https://www.blackrock.com/corporate/compliance/terms-and-conditions) say the content is *"solely for your personal, non-commercial use"* and may not be redistributed or reused *"for public or commercial purposes"* without permission. The older `.ajax?fileType=csv` URL now returns HTML. | [V] |
| 6 | **CoinGecko** | Demo plan: 100 calls/min, 10k credits/month, 1 year of daily and hourly history, **attribution required** next to displayed data (for example "Data provided by CoinGecko"), and the Demo key is required (`x_cg_demo_api_key`). The keyless public API answers `/ping` (HTTP 200) but is limited to about 5 calls/min, shared, and not for production. Sources: https://www.coingecko.com/en/api/pricing, https://docs.coingecko.com/docs/common-errors-rate-limit, https://docs.coingecko.com/docs/keyless-public-api, https://brand.coingecko.com/resources/attribution-guide | [V] |
| 7 | **Alpaca `adjustment` parameter** | Documented values `raw`, `split`, `dividend`, `spin-off`, `all`; default `raw`. *"`dividend`: adjust price for cash dividends"*; *"`all`: apply split, dividend, and spin-off adjustments"* (https://docs.alpaca.markets/reference/stockbars). **Whether the free plan returns `adjustment=all` bars, and whether they reconcile with Tiingo, needs a key.** | [V] docs / [U] free-plan behaviour |
| 8 | **Alpaca corporate actions** | `GET /v1/corporate-actions` returns `cash_dividends` with `rate`, `ex_date`, `record_date`, `payable_date`, `special`, `foreign`, etc.; `limit` up to 1000 (https://docs.alpaca.markets/reference/corporateactions-1). Free-plan availability and history depth are not stated. | [V] shape / [U] free plan |
| 9 | **Alpaca WebSocket connection limit** | *"…in many subscriptions (or without one) this limit is 1"*; exceeding it returns 406 `connection limit exceeded` (https://docs.alpaca.markets/docs/streaming-market-data). This is consistent with ADR-029: one process owns the stream. | [V] |
| 10 | **Alpaca IEX latest on the free plan** | The FAQ shows `GET /v2/stocks/AAPL/trades/latest` with the default `iex` feed working without a subscription. SIP latest needs a subscription (https://docs.alpaca.markets/docs/market-data-faq). | [V] docs |
| 11 | **Alpaca keyless crypto** | `GET data.alpaca.markets/v1beta3/crypto/us/bars` returns HTTP 200 **without credentials**. The earliest daily BTC/USD bar is **2021-01-01**. The latest-bar endpoint is also keyless. Stock bars without a key return HTTP 401. | [V] observed |
| 12 | **Alpaca batch symbol cap** | Not stated in the bars reference. `limit` (max 10,000) caps data points across all symbols. | [U] |
| 13 | **Alpaca Market Data terms** | Display and redistribution terms are in the "Market Data – Master Services Agreement" PDF (https://alpaca.markets/disclosures/market-data). Not yet reviewed. | [U] |
| 14 | **Tiingo** free (Starter) plan | 50 requests/h, 1,000/day, 1 GB/month, 500 unique symbols/month; *"Internal use means you may only use the data for your own personal use and you may not display or share the data with another person or organization."* Crypto and IEX inclusion on Starter is not legible on the pricing page; the counting rule for unique symbols is not stated. | [V] limits and licence / [U] crypto and IEX |
| 15 | **Nasdaq Data Link** | The site and docs did not return readable content (JS-rendered; the rate-limits page redirects). No free US equity or index dataset was confirmed. | [U]; not needed by the plan |
| 16 | **CVXPY + Clarabel on Windows** | CVXPY 1.9.4 with Clarabel installs from wheels on **Python 3.12.10 and 3.14.4** (Windows 11). Fully-invested min-variance matches the closed form to 6.2e-17. A long-only problem with 10% caps solves `optimal` and is feasible. The cap did not bind on this synthetic instance; binding-constraint and KKT tests are P4 work. | [V] |
| 17 | **OpenRouter model list** (public `/api/v1/models`, no key) | 472 models. 409 list `tools`, 411 list `structured_outputs`, 375 list both. 10 `:free` models, of which 4 list both. Pricing fields include `prompt`, `completion`, `input_cache_read`, `input_cache_write`, `internal_reasoning`, `web_search`. Shortlisting by tool-call validity and grounding needs a key (P6 eval harness). | [V] |

## 2. Consequences for the plan

1. **ADR-030 branch (R1): not yet decidable.**
   - The documentation makes branch 1 plausible: `adjustment=all` is documented to include cash dividends.
   - The free-plan behaviour and the Tiingo reconciliation need Alpaca and Tiingo keys. **R1 stays open and blocks the P1 gate.**
2. **Index benchmarks (licensing finding).**
   - FRED's S&P 500 and DJIA series are licensed third-party data, limited to 10 years, with a "reproduction prohibited" notice.
   - Decision for P1:
     - benchmark *computations* use the tracking ETFs (SPY/IVV, DIA, QQQ), which ADR-015 already prefers;
     - index *levels* are shown only in the local, private deployment, with the copyright notice, and are never exported.
   - Tracked as F-07 in `docs/REVIEW_FINDINGS.md`.
3. **Sector classification.**
   - The IVV file supplies GICS-named sectors for the 505 constituents, but only for personal, non-commercial use.
   - This matches the planned stance (local academic use, provenance shown).
   - SEC SIC is confirmed as the public-domain fallback.
4. **Crypto.**
   - Alpaca's keyless crypto history starts in 2021-01-01, giving about 5.9 years.
   - CoinGecko Demo gives only 1 year.
   - Crypto history therefore starts no earlier than 2021 unless another source is approved. This limits crypto estimation windows; the limit is recorded in `docs/MARKET_DATA_RESEARCH.md` §10.1.
5. **Calendar.** `exchange_calendars` is confirmed for 2026–2028. The cross-check is repeatable with `public_spikes.py`.
6. **Python 3.14.** CVXPY and Clarabel now work on 3.14. ADR-023 stays on 3.12 for the rest of the scientific stack; a 3.14 trial can follow in P4.

## 3. Blocked: needs the user's free API keys (in the local `.env`, never shared)

| Spike | Needs | What it settles |
|---|---|---|
| ADR-030 total-return branch: Alpaca `adjustment=all` vs Tiingo adjusted closes on JNJ, KO, XOM, O (REIT), HYG, NVDA (split), BRK.B (non-payer) | `ALPACA_API_KEY_ID`/`ALPACA_API_SECRET_KEY`, `TIINGO_API_TOKEN` | R1; acceptance is median abs diff ≤ 0.1% and correlation ≥ 0.999 |
| Alpaca corporate actions on the free plan; batch cap; IEX latest live | Alpaca keys | Branch 2 viability; ingestion batch size |
| Tiingo crypto/IEX on Starter; unique-symbol accounting | Tiingo token | Quota allocator design |
| FRED API (series metadata, rate behaviour) | `FRED_API_KEY` | Ingestion through the API instead of public CSV |
| OpenRouter tool-call and structured-output quality | `OPENROUTER_API_KEY` (credits are the user's decision) | Copilot model shortlist (P6) |
