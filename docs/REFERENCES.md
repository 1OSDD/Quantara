# References

Every reference used in the docs is listed here. There are three groups:

- **§1 Lecture materials:** the primary academic sources.
- **§2 External academic references:** clearly separated from the lectures.
- **§4 Official technical documentation:** each entry has its verification date.

**§3** tracks lecture material that is still pending.

---

## 1. Course materials (in `references/`)

| Abbr. | File | Pages | Notes |
|---|---|---|---|
| PI | ICS 487-261-Course Projects and Topics Presentation Instructions (1).pdf | 4 | Rubric, report requirements, schedule |
| PP | Portfolio_Optimizer_Proposal (4).pptx | 12 slides | Team 1 proposal |
| INTRO | Week 1-ICS 487-Course Introduction (1).pdf | 37 | Prof. Dr. Tarek Helmy El-Basuny, KFUPM-ICS |
| AG | Week 4-6 ICS 487-Intelligent Agents.pdf | 101 | Same author |
| KR | Weeks 8-11-ICS 487-Knowledge Representation Methods.pdf | 168 | Same author |
| CSP | Weeks 12-13-ICS 487-Constraint Satisfaction Problem.pdf | 89 | Same author |

**Course textbook** (recommended in INTRO p7). This book has not been reviewed for this plan, so cite chapter numbers only after checking them.

- Sharda, R., Delen, D., & Turban, E. *Analytics, Data Science, & Artificial Intelligence: Systems for Decision Support* (11th ed.). Pearson, 2019. INTRO p7 lists the author order as "Dursun Delen, Efraim Turban, Ramesh Sharda". Use the order printed on the book's cover.

## 2. External academic references

These sources support concepts outside the supplied lecture slides, or the domain (finance) methods. Before citing any of them in the report, verify the details against the original.

**AI, knowledge representation, agents and CSP**

- Russell, S., & Norvig, P. (2021). *Artificial Intelligence: A Modern Approach* (4th ed.). Pearson. Used for:
  - AC-3 and generalized arc consistency (ch. 6)
  - unification (ch. 9)
  - decision theory and value of information (ch. 15–16)
  - informed search (ch. 3)
  - conflict-resolution strategies in production systems
- Aamodt, A., & Plaza, E. (1994). Case-based reasoning: Foundational issues, methodological variations, and system approaches. *AI Communications*, 7(1), 39–59.
- Junker, U. (2004). QuickXplain: Preferred explanations and relaxations for over-constrained problems. *Proceedings of AAAI-04*, 167–172.
- Rao, A. S., & Georgeff, M. P. (1995). BDI agents: From theory to practice. *Proceedings of ICMAS-95*, 312–319.
- Forgy, C. L. (1981). *OPS5 User's Manual*. Carnegie-Mellon University. Used for recency, refractoriness and LEX/MEA conflict resolution.
- Hwang, C.-L., & Yoon, K. (1981). *Multiple Attribute Decision Making: Methods and Applications*. Springer. Used for TOPSIS.
- FIPA (2002). *FIPA ACL Message Structure Specification* (SC00061G). Used for agent message performatives.

**Finance**

- Markowitz, H. (1952). Portfolio selection. *The Journal of Finance*, 7(1), 77–91.
- Tobin, J. (1958). Liquidity preference as behavior towards risk. *Review of Economic Studies*, 25(2), 65–86.
- Sharpe, W. F. (1964). Capital asset prices: A theory of market equilibrium under conditions of risk. *The Journal of Finance*, 19(3), 425–442.
- Sharpe, W. F. (1966). Mutual fund performance. *Journal of Business*, 39(1), 119–138. Source of the Sharpe ratio.
- Sortino, F. A., & Price, L. N. (1994). Performance measurement in a downside risk framework. *Journal of Investing*, 3(3), 59–64.
- Black, F., & Litterman, R. (1992). Global portfolio optimization. *Financial Analysts Journal*, 48(5), 28–43.
- Ledoit, O., & Wolf, M. (2004). A well-conditioned estimator for large-dimensional covariance matrices. *Journal of Multivariate Analysis*, 88(2), 365–411.
- Ledoit, O., & Wolf, M. (2004). Honey, I shrunk the sample covariance matrix. *Journal of Portfolio Management*, 30(4), 110–119.
- James, W., & Stein, C. (1961). Estimation with quadratic loss. *Proceedings of the Fourth Berkeley Symposium*, 1, 361–379.
- Jorion, P. (1986). Bayes–Stein estimation for portfolio analysis. *Journal of Financial and Quantitative Analysis*, 21(3), 279–292.
- Michaud, R. O. (1989). The Markowitz optimization enigma: Is "optimized" optimal? *Financial Analysts Journal*, 45(1), 31–42.
- DeMiguel, V., Garlappi, L., & Uppal, R. (2009). Optimal versus naive diversification: How inefficient is the 1/N portfolio strategy? *Review of Financial Studies*, 22(5), 1915–1953.
- López de Prado, M. (2016). Building diversified portfolios that outperform out of sample. *Journal of Portfolio Management*, 42(4), 59–69. Source of HRP.
- Spinu, F. (2013). An algorithm for computing risk parity weights. SSRN 2297383.
- Cornuéjols, G., & Tütüncü, R. (2007). *Optimization Methods in Finance*. Cambridge University Press. Used for the max-Sharpe convex reformulation.
- Rockafellar, R. T., & Uryasev, S. (2000). Optimization of conditional value-at-risk. *Journal of Risk*, 2(3), 21–41.
- Politis, D. N., & Romano, J. P. (1994). The stationary bootstrap. *JASA*, 89(428), 1303–1313.
- Fabozzi, F. J. (ed.). *Bond markets / fixed income analysis* texts. Source of the duration and convexity approximation. Choose one specific edition before citing.

**Suitability and governance** (design inspiration only; Quantara claims no compliance)

- CFA Institute. Guidance on suitability, covering risk tolerance (willingness) versus risk capacity (ability). Cite the specific CFA Institute publication once it is selected.
- U.S. SEC Regulation Best Interest (2019) and FINRA Rule 2111 (Suitability). Cited for context only.
- NIST (2023). *AI Risk Management Framework (AI RMF 1.0)*. Used as a governance vocabulary reference.

## 3. Pending lecture references

These topics appear in the syllabus (INTRO p9–10), but their decks were not supplied. Until a deck is added, each concept cites the External sources in §2 and is labelled "E" in `docs/COURSE_TRACEABILITY.md`.

| Syllabus topic (INTRO p10) | Weeks | Concepts affected | Current external source | Action when the deck arrives |
|---|---|---|---|---|
| First-Order Logic, Uncertainty, Probabilistic Reasoning, Bayesian decision analysis, value of information | 6–8 | C-K29, C-X03, C-X04 | Russell & Norvig; Black & Litterman | Re-map rows; align terminology (e.g. VOI) |
| Machine Learning for Knowledge Extraction (supervised, unsupervised, RL) | 8–9 | C-X05, C-A15 | López de Prado; scikit-learn docs | Re-map; check whether the deck prescribes specific algorithms |
| IDSS Architecture | 10–11 | C-X06, C-F09, C-F10 | KR p3; AG p8; textbook | Verify that the layer naming matches |
| IDSS Analysis, Design and Implementation | 11–12 | C-X07 | Textbook | Align the report's methodology section |
| Case-Based Reasoning | 12–13 | C-X01, C-O03 | Aamodt & Plaza | Align the CBR cycle terminology and the similarity measures taught |
| Informed Search Algorithms | 4–5 | C-X08 | Russell & Norvig | Re-evaluate whether any feature should use informed search |
| Expert Systems (if a separate deck exists) | 4–5 | C-K01 | KR p17–21 | Re-map |

**How to add a deck:**

1. Place the file in `references/`.
2. Extract its text with PyMuPDF.
3. Update the traceability rows with exact pages, and change the class from E to L.
4. Note any differences between how the deck teaches the concept and how Quantara implements it.

## 4. Official technical documentation

All entries below were verified on 2026-11-30 unless marked otherwise. The verified content is summarised in `docs/MARKET_DATA_RESEARCH.md` and `docs/AI_COPILOT.md`.

**Market data**

| Source | URL | Status |
|---|---|---|
| Alpaca: About Market Data API | https://docs.alpaca.markets/docs/about-market-data-api | Verified |
| Alpaca: Market Data FAQ | https://docs.alpaca.markets/docs/market-data-faq | Verified |
| Alpaca: Historical Stock Data | https://docs.alpaca.markets/docs/historical-stock-data-1 | Verified |
| Tiingo: Pricing | https://www.tiingo.com/about/pricing | Verified |
| Tiingo: End-of-Day docs | https://www.tiingo.com/documentation/end-of-day | Verified |
| FRED: API docs | https://fred.stlouisfed.org/docs/api/fred/ | Verified |
| FRED: Terms of use | https://fred.stlouisfed.org/docs/api/terms_of_use.html | Verified |
| FRED: series/observations | https://fred.stlouisfed.org/docs/api/fred/series_observations.html | Verified |
| FRED: series pages DGS3MO, DTB3, DGS10 | https://fred.stlouisfed.org/series/DGS3MO (etc.) | Verified |
| FRED: IBA data removal notice (LBMA gold) | Reached via https://fred.stlouisfed.org/series/GOLDAMGBD228NLBM | Verified |
| SEC: EDGAR APIs | https://www.sec.gov/search-filings/edgar-application-programming-interfaces | Verified |
| SEC: Webmaster FAQ, developers section | https://www.sec.gov/os/webmaster-faq#developers | Verified |
| Massive: Pricing | https://massive.com/pricing | Partially rendered |
| Massive: Docs | https://massive.com/docs | Verified |
| Twelve Data: Pricing | https://twelvedata.com/pricing.md | Verified |
| Alpha Vantage: Premium | https://www.alphavantage.co/premium/ | Verified |
| Alpha Vantage: Support | https://www.alphavantage.co/support/ | Verified |
| Alpha Vantage: Documentation | https://www.alphavantage.co/documentation/ | Verified |
| Finnhub: Pricing | https://finnhub.io/pricing | **Not verified** (no content returned) |
| CoinGecko: Pricing | https://www.coingecko.com/en/api/pricing | **Not verified** (TLS error) |
| CoinGecko: Docs | https://docs.coingecko.com | **Not verified** (TLS error) |
| MSCI: GICS overview and methodology | https://www.msci.com/our-solutions/indexes/gics | Search-level only |

**Market calendars**

| Source | URL |
|---|---|
| exchange_calendars | https://github.com/gerrymanoim/exchange_calendars |
| pandas_market_calendars | https://pypi.org/project/pandas-market-calendars |

Both are search-level only. Verify them in P0.

**OpenRouter**

| Source | URL | Status |
|---|---|---|
| Quickstart | https://openrouter.ai/docs/quickstart | Verified |
| Tool calling | https://openrouter.ai/docs/features/tool-calling | Verified |
| Structured outputs | https://openrouter.ai/docs/features/structured-outputs | Verified |
| Provider routing | https://openrouter.ai/docs/features/provider-routing | Verified |
| Model fallbacks | https://openrouter.ai/docs/guides/routing/model-fallbacks | Verified |
| Limits | https://openrouter.ai/docs/api-reference/limits | Verified |
| Privacy and logging | https://openrouter.ai/docs/features/privacy-and-logging | Verified |
| Zero data retention | https://openrouter.ai/docs/guides/features/zdr | Verified |
| Streaming | https://openrouter.ai/docs/api_reference/streaming | Verified |
| Management API keys | https://openrouter.ai/docs/guides/overview/auth/management-api-keys | Verified |
| Models list | https://openrouter.ai/api/v1/models | Pricing fields absent in the fetched response; re-check in P6 |

**Libraries** (to be pinned in P0, with documentation links added to this file at that time)

- FastAPI
- Pydantic
- SQLAlchemy
- Alembic
- CVXPY
- Clarabel
- scikit-learn (`covariance.LedoitWolf`)
- TradingView Lightweight Charts (Apache-2.0; attribution required)
- Apache ECharts
- TanStack Router and TanStack Query
- shadcn/ui
- Playwright
- axe-core
- Hypothesis
- PyPortfolioOpt (test oracle only)
