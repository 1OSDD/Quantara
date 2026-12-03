# Financial Models: Mathematics, Assumptions and Limitations

## Scope and contracts

All models live in pure engine modules:
- `analytics/`
- `optimization/`
- `scenarios/`
- `backtest/`

Every engine function takes:
- explicit inputs: a returns matrix, weights and parameters
- an `as_of` date
- a dataset snapshot ID

Every engine function returns:
- a typed result
- diagnostics
- warnings

**Estimates are not forecasts.** Historical statistics describe the past. They are not guarantees of future returns. The UI must show this message wherever expected returns appear (FR-OPT-12).

---

## 1. Notation and conventions

| Symbol | Meaning |
|---|---|
| $P_{i,t}$ | Total-return-adjusted close (split and dividend adjusted) of asset *i* on session *t* |
| $r_{i,t} = P_{i,t}/P_{i,t-1} - 1$ | Simple daily return (used for portfolio aggregation) |
| $\ell_{i,t} = \ln(P_{i,t}/P_{i,t-1})$ | Log return (used only where stated) |
| $w \in \mathbb{R}^n$ | Portfolio weights; $\mathbf{1}^\top w = 1$ (cash is an explicit asset) |
| $\mu, \Sigma$ | Estimated annualised mean vector and covariance matrix |
| $r_f$ | Annualised risk-free rate (DGS3MO); daily $r_{f,d} = (1+r_f)^{1/252}-1$ |
| $A = 252$ | Trading sessions per year (equities and ETFs). Crypto data is resampled to XNYS sessions when mixed with equities (see §1.3). |

### 1.1 Price basis (ADR-015, ADR-030)
Analytics aim to use total-return prices. Each daily series carries exactly one basis:

| Basis | Construction | UI label |
|---|---|---|
| `split_dividend` | Provider's split- and dividend-adjusted close | "Total return" |
| `reconstructed` | Built from split-adjusted closes and cash dividends (below) | "Total return (reconstructed)" |
| `split_only` | Split-adjusted closes with no dividend data | "Price return: excludes dividends" |

Raw unadjusted closes are never used for analytics.

**Reconstruction.**

$$P^{TR}_t = P^{TR}_{t-1}\,\frac{P_t + D_t}{P_{t-1}}$$

- $P_t$ is the split-adjusted close.
- $D_t$ is the cash dividend whose ex-date is $t$. It is in the same split-adjusted share units as $P$, that is, divided by the cumulative split factor applied after $t$. $D_t = 0$ on other days.
- The base value is $P^{TR}_{t_0} = P_{t_0}$.
- A reconstructed series is accepted only after the reconstruction method passes reconciliation against provider-adjusted series (`docs/EVALUATION_PLAN.md` §4.1; ADR-030 item 5).

**Compatibility policy (ADR-031, which supersedes the mixing rules of ADR-030 item 4).** It applies to every computation over several assets. Only participating assets count, meaning those with non-zero or unknown weight. Implementation: `core/basis.py` (`assess`, `assert_comparable`).

| Output kind | All total return | All price return (`split_only`) | Mixed |
|---|---|---|---|
| Risk-only: volatility, correlation, VaR/CVaR, beta, risk contributions, HHI, DR, min-variance, risk parity, HRP | Allowed | Allowed, with a `DATA_BASIS_PRICE_ONLY` warning naming the assets | Allowed, with the warning. The bias is small: one ex-date step of about the quarterly dividend. |
| Mean-descriptive: Sharpe, Sortino, CAGR, realised performance | Allowed | Allowed with the warning; the result is labelled price return | Allowed with the warning; the result is labelled `mixed` and cannot be compared (below) |
| Return-sensitive optimisation: O2–O5, O7, utility ranking, backtests of these | Allowed | **Refused** unless the caller opts in explicitly; then labelled price return | **Always refused** (`DATA_BASIS_INCOMPATIBLE`). Remedies: upgrade the series (ADR-030 quota), exclude the assets, or use a risk-only objective. |
| Headline experiments (EXP-01..03 and any reported evaluation) | Allowed only when every series shares **one identical** basis (for example all `split_dividend` from one provider) | Refused | Refused |

**Comparisons.** Comparing returns across results (alternative vs alternative, portfolio vs benchmark) requires one shared, non-mixed return class. Otherwise the result is `DATA_BASIS_INCOMPATIBLE`. The disclosed bias of price return is that each affected asset's expected return is understated by roughly its dividend yield. Dividends are never imputed from an assumed yield.

Every result records its basis (`source.basis`) and a basis coverage summary: the share of portfolio weight on each basis.

### 1.2 Annualisation
- Arithmetic mean: $\hat\mu^{ann} = A\,\bar r$
- Volatility: $\hat\sigma^{ann} = \sqrt{A}\, s$
- Realised performance: CAGR $= (V_T/V_0)^{A/T} - 1$

The UI labels which of these it shows ("annualised average", "compound annual growth").

### 1.3 Mixed calendars
Crypto trades every day; equities trade on XNYS sessions. For joint estimation, crypto prices are sampled at the XNYS session close timestamp, using the last trade at or before 16:00 ET. Returns are then computed across sessions, so a weekend's crypto move is absorbed into Monday's return. This choice is documented as an assumption in every result that includes crypto.

### 1.4 Data sufficiency
These minimums are policy assumptions:
- 252 sessions for volatility or correlation shown to users
- 504 sessions for optimisation inputs
- coverage ratio ≥ 95%

Results that fall below a minimum carry warnings or are refused, according to the meta-rules in `docs/INTELLIGENCE_DESIGN.md` §3.4 (MR-DQ-01, MR-UNCERT-01).

---

## 2. Return and risk metrics (`analytics/`)

| Metric | Definition | Notes |
|---|---|---|
| Portfolio return | $r_{p,t} = w_{t-1}^\top r_t$ | Weights drift between rebalances in backtests (§7) |
| Volatility | $\sigma_p = \sqrt{w^\top \Sigma w}$ (ex-ante); $\sqrt{A}\,\mathrm{std}(r_p)$ (realised) | Ex-ante and realised values are labelled distinctly |
| Downside deviation | $DD = \sqrt{A \cdot \frac{1}{T}\sum_t \min(r_{p,t}-r_{f,d},0)^2}$ | Target = $r_f$ |
| Sharpe ratio | $(\hat\mu_p - r_f)/\hat\sigma_p$ | Annualised; $r_f$ averaged over the window |
| Sortino ratio | $(\hat\mu_p - r_f)/DD$ | |
| Max drawdown | $\mathrm{MDD} = \max_t \left(1 - V_t/\max_{s\le t} V_s\right)$ | Also report the peak date, trough date and recovery date (or "not recovered") |
| Beta | $\beta_p = \mathrm{Cov}(r_p, r_m)/\mathrm{Var}(r_m)$ | Market proxy = SPY (tracking proxy, ADR-014). Shown only for equity-dominant portfolios, or labelled otherwise |
| Historical VaR$_\alpha$ | $-\,Q_{1-\alpha}(r_p)$ over the window | 1-day, α ∈ {95%, 99%}; scaling to 10 days via √10 is labelled an approximation |
| Historical CVaR$_\alpha$ | $-\,\mathbb{E}[r_p \mid r_p \le -\mathrm{VaR}_\alpha]$ | Preferred for crypto-heavy portfolios |
| Parametric VaR | $-(\mu_d + z_{1-\alpha}\sigma_d)$ | Shown with a normality caveat; compared against historical VaR |
| Correlation | $\rho_{ij} = \Sigma_{ij}/\sqrt{\Sigma_{ii}\Sigma_{jj}}$ | Shown as a heatmap with hierarchical ordering |
| Concentration (HHI) | $H = \sum_i w_i^2$; effective N $= 1/H$ | Also computed at sector and asset-class level |
| Diversification ratio | $DR = \frac{\sum_i w_i\sigma_i}{\sigma_p}$ | ≥ 1; higher means more diversification benefit |
| Risk contributions | $MCR_i = (\Sigma w)_i/\sigma_p$; $RC_i = w_i\,MCR_i$; $\%RC_i = RC_i/\sigma_p$ | $\sum_i RC_i = \sigma_p$ (tested invariant) |
| Tracking error and information ratio | $TE = \sqrt{A}\,\mathrm{std}(r_p - r_b)$; $IR = (\hat\mu_p - \hat\mu_b)/TE$ | Against the selected benchmark proxy |
| Liquidity | 20-session median dollar ADV; days-to-liquidate $= \text{position value} / (k\cdot ADV)$, where $k$ is a participation-rate policy assumption (10%) | Only meaningful for large hypothetical amounts |
| Currency exposure | All instruments are USD | Shown as "USD 100%". If the user sets a SAR display currency, conversion uses the official 3.75 peg, labelled |

### 2.4 Risk-free rate conventions
- Source series: DGS3MO (percent, investment basis).
- Missing days (holidays) are forward-filled for at most 5 sessions, then marked `STALE`.
- The Sharpe ratio uses the mean of the daily $r_{f,d}$ over the evaluation window.

---

## 3. Estimation (`analytics/estimation.py`)

### 3.1 Windows
- **Default estimation window:** 3 years (756 sessions) of daily returns.
- **Options:** 1, 3, 5 or 10 years, or since inception, constrained by the data available.
- **Windowing:** rolling windows, with optional exponential weighting (half-life is a parameter; default off).

### 3.2 Covariance: Ledoit–Wolf shrinkage (default)
The estimator shrinks the sample covariance toward a structured target $F$ (constant correlation or scaled identity):

$$\hat\Sigma_{LW} = \delta^* F + (1-\delta^*) S$$

- The shrinkage intensity $\delta^*$ is estimated analytically (Ledoit & Wolf 2004; implemented with `sklearn.covariance.LedoitWolf`, which uses the scaled-identity target).
- The constant-correlation target is a Could, implemented manually.
- Sample covariance is available as a labelled alternative.
- **PSD guarantee:** eigenvalues are clipped at ε = 1e−10·trace/n, and the number of clipped eigenvalues is reported.

### 3.3 Expected returns
| Method | Formula | Label in UI |
|---|---|---|
| Historical mean | $\hat\mu_i = A\,\bar r_i$ | "Naive historical: high estimation error" |
| James–Stein shrinkage (default) | $\hat\mu^{JS}_i = t_i + (1-c)(\hat\mu_i - t_i)$ toward the **equal-Sharpe target** $t_i = r_f + \bar S\,\hat\sigma_i$, $\bar S = \frac1n\sum_i(\hat\mu_i - r_f)/\hat\sigma_i$; positive-part, heteroscedastic $c = \min\left(1, \frac{n-3}{\sum_i z_i^2}\right)$ with $z_i = (\hat\mu_i - t_i)/(\hat\sigma_i/\sqrt T)$ (n−3 because the target's slope is estimated; requires n ≥ 4) | "Estimate from past prices, shrunk toward an equal return-per-risk target" |
| CAPM-implied | $\mu_i = r_f + \beta_i(\mathbb E[r_m]-r_f)$ | Requires an explicit market-premium assumption entered or confirmed by the user |
| Black–Litterman (Should, P8) | $\mu_{BL} = [(\tau\Sigma)^{-1} + P^\top\Omega^{-1}P]^{-1}[(\tau\Sigma)^{-1}\Pi + P^\top\Omega^{-1}q]$, with $\Pi = \delta\Sigma w_{mkt}$ | "Bayesian blend of equilibrium prior and your views" |

Notes on the James–Stein formula (revised 2026-12-01, ADR-033):
- $T$ is the window length in years; $\hat\sigma_i$ is the annualised volatility from the (Ledoit–Wolf) covariance diagonal.
- **Target.** The earlier target was the cross-sectional grand mean $\bar\mu\mathbf 1$. With full shrinkage ($c = 1$, common for short windows) every asset received the *same* expected return, so a bond fund was "expected" to earn a stock-like 22.6% and the optimiser concentrated in it. The equal-Sharpe target keeps the ordering of risk and return: low-volatility assets are shrunk toward low returns. It is a **Quantara modelling assumption** (an "equal reward per unit of risk" prior, in the spirit of Jorion's 1986 Bayes–Stein estimator, whose target is the minimum-variance portfolio's return), not a result from the course material.
- **Riskless asset (cash).** Cash is *not* estimated. Its expected return is $r_f$, the latest stored DGS3MO observation when it is at most 10 days old (`max_yield_age_days`), otherwise the mean over the window, and its variance and covariances are exactly 0. Shrinkage applies to the risky columns only. Before 2026-12-01 cash went through James–Stein and Ledoit–Wolf with the risky assets, which gave it a stock-like return at near-zero volatility (a suggested portfolio 80.7% in cash showed a 12.45% return at 2.38% volatility). Tests: `test_cash_is_riskless_and_not_shrunk`, `test_james_stein_shrinks_toward_equal_sharpe`.
- **Cash as a candidate (ADR-041).** Suggestions consider cash only when the portfolio holds it or the investor adds it; the profile's cash minimum and maximum then apply. When the investments considered cannot meet the limits, the policy's broad diversifier funds are considered instead of parking the rest in cash.
- **Risk-free rate source.** FRED DGS3MO (3-month Treasury, investment basis). FRED's keyless series download was cross-checked against the U.S. Treasury daily par yield curve: 681 daily pairs, maximum absolute difference 0.00 percentage points (`artifacts/experiments/rate_crosscheck.json`). There is no hard-coded fallback rate; if the rate is missing, cash and Sharpe ratios are reported as unavailable.
- **Units.** Returns are simple and arithmetic. Annualisation is mean × 252 (× 365 for crypto-only sets) and volatility × √252; the Sharpe ratio is $(\mu - r_f)/\sigma$ on the same annual basis.

Notes on Black–Litterman:
- It is the course's Bayesian element. The decks on Bayesian analysis are pending; the formula is from Black & Litterman (1992), as presented in standard texts.
- $w_{mkt}$ comes from benchmark proxy weights or an equal-weight prior, labelled accordingly.

**Validation (EXP-03):** estimators are compared out-of-sample, so the default choice rests on evidence (ADR-016).

### 3.3b Asset-class priors and Bayesian blend (default since 2026-12-02; ADR-034)
The optimiser's expected returns no longer use the equal-Sharpe James–Stein target of §3.3 (kept for EXP-11 comparison). For each risky asset $i$ of class $c$:

- prior $p_i$: equity and real estate $r_f + \max(\beta_i, 0)\,ERP$ (β to SPY on the same window); bonds the stored Treasury yield of a matching maturity (DGS3MO, DGS2 or DGS10) when fresh, else the equity formula; commodities $r_f + \pi_{comm}$; crypto $r_f + \pi_{crypto}$;
- blend $\mu_i = p_i + w_i (h_i - p_i)$ with $w_i = \dfrac{1/se_i^2}{1/se_i^2 + 1/\tau_c^2}$, $se_i = \sigma_i/\sqrt{T}$, $h_i$ the window's annualised mean, $T$ the window in years;
- parameters ($ERP = 5\%$, $\pi_{comm} = \pi_{crypto} = 0$, τ per class) are Quantara policy assumptions in `knowledge/policies/estimation.yaml`;
- every run reports the mix under "prior only", "half / double trust in history" and "history only" (sensitivity).

Validation: EXP-11 (`docs/EVALUATION_PLAN.md` §5). Limitations: bond priors ignore credit spreads (LQD, HYG) and inflation compensation (TIP); parameters were chosen after the evaluation period.

### 3.4 Estimation uncertainty disclosure
For each optimisation, a bootstrap is run (B = 200 resamples of the estimation window by stationary block bootstrap, block length 20) and re-solved. The engine reports:
- weight dispersion (5th–95th percentile per asset)
- the frequency of the frontier position
- the "Weight stability" badge, which signals high instability in the UI

---

## 4. Portfolio optimisation (`optimization/`, CVXPY + Clarabel; ADR-005)

### 4.1 Feasible set W (shared by all problems)
$$\mathcal W = \{w : \mathbf 1^\top w = 1,\ l \le w \le u,\ G w \le h,\ w_j = \bar w_j\ (j\in\text{locked}),\ w_k = 0\ (k\in\text{excluded})\}$$

| Element | Content |
|---|---|
| $l, u$ | Per-asset bounds. Long-only by default ($l \ge 0$). Shorting is out of scope (Won't). |
| $G w \le h$ | Sector, asset-class and group caps and floors, e.g. $\sum_{i\in\text{Tech}} w_i \le 0.30$. Policy constraints from the investor profile, e.g. crypto ≤ 5%. |
| Locked | Holdings fixed at a user value |
| Turnover (optional) | $\lVert w - w_0\rVert_1 \le \tau$, or a penalty $\kappa\lVert w - w_0\rVert_1$ |
| Cardinality and minimum position | **Not** in the convex problem. Handled by the CSP stage (ADR-017; `docs/INTELLIGENCE_DESIGN.md` §5) |

### 4.2 Problems
| ID | Problem | Formulation |
|---|---|---|
| O1 | Minimum variance | $\min_w w^\top\Sigma w$ s.t. $w\in\mathcal W$ |
| O2 | Maximum Sharpe (tangency) | Homogenised convex reformulation (Cornuéjols & Tütüncü): $\min_{y,\kappa} y^\top\Sigma y$ s.t. $(\mu - r_f\mathbf 1)^\top y = 1$, $\mathbf 1^\top y = \kappa$, $\kappa l \le y \le \kappa u$, $Gy \le \kappa h$, $\kappa \ge 0$; then $w = y/\kappa$. Requires $\max_{w\in\mathcal W}(\mu-r_f)^\top w > 0$; otherwise the problem is reported as infeasible with that reason. Locked weights become $y_j = \kappa\bar w_j$. |
| O3 | Mean–variance utility | $\max_w \mu^\top w - \frac{\lambda}{2} w^\top\Sigma w - \kappa\lVert w-w_0\rVert_1$, where λ comes from the investor profile (§8) |
| O4 | Target return | $\min_w w^\top\Sigma w$ s.t. $\mu^\top w \ge R^*$, $w\in\mathcal W$. Infeasible if $R^* > \max_{\mathcal W}\mu^\top w$ |
| O5 | Target risk | $\max_w \mu^\top w$ s.t. $w^\top\Sigma w \le \sigma^{*2}$, $w\in\mathcal W$ (SOCP) |
| O6 | Risk parity / risk budget | $\min_{y>0} \frac12 y^\top\Sigma y - \sum_i b_i\ln y_i$; $w = y/\mathbf 1^\top y$ (Spinu 2013). Exact budgets hold only with no other constraints. With additional constraints the engine solves a constrained version and reports the achieved vs target %RC. |
| O7 | Efficient frontier | Solve O4 for a grid of 30–50 values of $R^*$ between the O1 return and $\max_{\mathcal W}\mu^\top w$. Only the non-dominated part is drawn. |
| O8 | HRP (Should) | López de Prado (2016): correlation distance $d_{ij}=\sqrt{(1-\rho_{ij})/2}$, single-linkage clustering, quasi-diagonalisation, recursive bisection with inverse-variance allocation. Constraints are applied by post-projection onto $\mathcal W$ (QP), and the projection distance is reported. |
| O9 | Equal weight (baseline) | $w_i = 1/n$ over investable candidates, projected onto $\mathcal W$ if needed |

### 4.3 Tangency portfolio, CML and risk-free allocation (ADR-018)
- **Tangency portfolio:** $T$ is the solution of O2 under the user's constraints.
- **Capital Market Line:** $\mathbb E[r] = r_f + \frac{\mu_T - r_f}{\sigma_T}\sigma$.
  - It is drawn for $\sigma\in[0,\sigma_T]$ (lending) by default.
  - Borrowing ($\sigma>\sigma_T$) is shown only when the user enables "leverage at $r_f$". It is labelled as an unrealistic textbook assumption: retail borrowing costs exceed $r_f$.
- **Optimal split between risk-free and tangency (two-fund separation, Tobin 1958):** with risk aversion $\lambda$,
  $$y^* = \frac{\mu_T - r_f}{\lambda\sigma_T^2}$$
  This is clipped to $[0,1]$ without leverage. The final portfolio is $y^* T + (1-y^*)\,\text{CASH}$.
- **Theory caveats displayed:**
  - Under constraints the frontier is not the unconstrained Markowitz hyperbola.
  - Single-period mean–variance assumptions apply.
  - Estimates are noisy (§3.4).

### 4.4 Solver diagnostics (exposed in the Inspector)
Each solve records:
- status
- solver name and version
- iterations
- solve time
- primal and dual residuals
- objective value
- active constraints (dual > 1e−6)
- condition number of $\Sigma$

The Inspector explains active constraints, e.g. "Sector cap Tech binding at 30%; its shadow price indicates ...".

### 4.5 Numerical correctness checks (tests)
- **Unconstrained minimum variance** ($\mathbf 1^\top w=1$ only) equals the closed form $w^* = \Sigma^{-1}\mathbf 1/(\mathbf 1^\top\Sigma^{-1}\mathbf 1)$ within 1e−6.
- **Unconstrained tangency** ($\mathbf 1^\top w=1$ only, shorting allowed in the test) equals $\Sigma^{-1}(\mu - r_f\mathbf 1)$ normalised, within 1e−6.
- **KKT residuals** are ≤ 1e−6 on random PSD instances (property tests).
- **Frontier monotonicity:** variance is non-decreasing in $R^*$ along the efficient frontier.
- **Cross-check:** results match PyPortfolioOpt on 50 random instances within 1e−4 (test oracle only).
- **Invariants:** $\sum w = 1$; bounds respected within 1e−8; $\sum RC_i = \sigma_p$.

---

## 5. Constraint catalogue (shared by the CSP and CVXPY layers)

| Constraint | Type | Hard/Soft | Source |
|---|---|---|---|
| Budget $\sum w = 1$ | n-ary linear | Hard | System |
| Per-asset min and max | Unary | Hard | User / policy |
| Locked holding | Unary (equality) | Hard | User |
| Excluded asset | Unary | Hard | User restriction |
| Sector cap or floor | n-ary linear | Hard | Profile policy / user |
| Asset-class cap or floor | n-ary linear | Hard | Profile policy / user |
| Min/max number of holdings | Cardinality | Hard | User |
| Minimum position if held | Semi-continuous ($w_i = 0 \lor w_i \ge m$) | Hard | User / policy |
| Max turnover | n-ary | Hard or Soft | User |
| Preferred assets or sectors | Preference | Soft (cost) | User |
| Target volatility band | Quadratic | Soft (CSP), Hard (O5) | Profile |
| ESG/ethical or Shariah screens (Could) | Unary exclusion | Hard | User |

**Conflicts** (e.g. min holdings × min position > 100%, or locked weights exceeding a sector cap) are detected by the CSP infeasibility explainer before any solver call.

---

## 6. Scenario analysis (`scenarios/`)

**Scenarios are hypothetical "what-ifs". They are not forecasts.**

Every result displays:
- the method
- the assumptions
- the estimation window
- a "not a prediction" notice

### 6.1 Shock propagation: conditional Gaussian
The user shocks a subset $S$ of factors or assets by $s$ (e.g. SPY −20%, XLK −30%, GLD +10%, BTC −50%). The other assets $O$ receive the conditional mean under joint normality of returns over the scenario horizon:

$$\mathbb E[r_O \mid r_S = s] = \mu_O + \Sigma_{OS}\Sigma_{SS}^{-1}(s - \mu_S)$$

- $\Sigma$ is the Ledoit–Wolf covariance, scaled to the horizon.
- $\mu$ is set to 0 by default for short horizons, as an assumption.
- **Output:**
  - portfolio P&L $= w^\top \hat r$
  - per-asset contributions
  - an uncertainty band from the conditional covariance $\Sigma_{OO} - \Sigma_{OS}\Sigma_{SS}^{-1}\Sigma_{SO}$ (±1.645σ)
- **Limitations shown:**
  - linear dependence only
  - correlations rise in crises, so this understates joint tails
  - the estimation window determines the result

### 6.2 Interest-rate shocks: bond ETFs
- **Price change:** $\Delta P/P \approx -D_{mod}\,\Delta y + \tfrac12 C\,(\Delta y)^2$.
- **Inputs:** effective duration $D$ and convexity $C$ per bond ETF are reference data with provenance (issuer fact sheet, date). They are refreshed manually and flagged `STALE` after 90 days.
- **Spillover to equities:** propagated via §6.1 using TLT/IEF as the conditioning variable. This is labelled "empirical co-movement, not a causal model".

### 6.3 Historical crisis replay
| Scenario | Window (peak→trough) | Notes |
|---|---|---|
| Global Financial Crisis | 2007-10-09 → 2009-03-09 | Requires Tiingo long history. Assets without data in the window are shown as `UNAVAILABLE`, or replaced by a user-approved labelled proxy (e.g. IBIT → BTC spot is unavailable in 2008, so excluded) |
| COVID crash | 2020-02-19 → 2020-03-23 | |
| 2022 rate shock | 2022-01-03 → 2022-10-12 | Equities and bonds fell together |
| User-defined window | Any | |

- **Output:** the portfolio path, drawdown and contributions using actual realised returns over the window.
- **Disclosure:** coverage (which assets were present) and proxies used.

### 6.4 Custom shocks
- The user may define asset-level or sector-level shocks.
- Sector shocks are applied to sector ETFs and equities in that sector, using sector membership from the semantic network.
- Unshocked assets are either propagated (§6.1) or held at 0, depending on the user's choice, which is shown.

---

## 7. Backtesting (`backtest/`)

### 7.1 Design
- **Walk-forward evaluation.** At each rebalance date $t_k$:
  1. Estimate on $[t_k - W, t_k)$.
  2. Optimise.
  3. Trade at the close of $t_k$, or at the next open in a variant.
  4. Hold with drifting weights until $t_{k+1}$.
- **Point-in-time guard.** Engines receive a `PITView(as_of=t_k)` object. Reading any data after `as_of` raises `LookAheadError`. This is a tested invariant (EXP-10).
- **Rebalancing options:**
  - calendar (monthly or quarterly)
  - threshold (absolute drift > 5 pp)
  - none (buy-and-hold)
- **Transaction costs:** $c\cdot\lVert w_{new} - w_{drifted}\rVert_1$ with $c$ in bps (default 5 bps for ETFs and 10 bps for equities, as assumptions). Sensitivity runs use 0, 10 and 25 bps.
- **Cash** earns $r_{f,d}$ daily.
- **Strategies compared:**
  - O1, O2, O3 and O6
  - HRP
  - equal weight
  - 60/40 proxy (SPY/AGG)
  - SPY buy-and-hold
  - user portfolio buy-and-hold
- **Metrics:**
  - CAGR, volatility, Sharpe, Sortino, MDD
  - Calmar ratio (CAGR / MDD)
  - turnover and total cost
  - hit rate
  - rolling 1-year Sharpe

### 7.2 Biases and controls
| Bias | Control |
|---|---|
| Look-ahead | PIT guard; estimation windows end strictly before $t_k$; tests use synthetic data where future values are poisoned |
| Survivorship | Stock-level backtests use current S&P 500 constituents and are labelled "survivorship-biased (current constituents)". Headline experiments use ETF and asset-class universes. |
| Data snooping and overfitting | Parameters (window, λ, rebalancing) are fixed before the evaluation period. Sensitivity grids are reported in full, not cherry-picked. Out-of-sample period is held out (§7.3). |
| Corporate actions | Adjusted total-return prices; reconciliation checks (`docs/MARKET_DATA_RESEARCH.md` §7) |
| Inception gaps | Assets enter the candidate set only once 504 sessions of history exist at $t_k$ |

### 7.3 In-sample vs out-of-sample
- **Development or in-sample:** the period before the hold-out start.
- **Hold-out (out-of-sample):** the last 24 months of available data. It is evaluated once per pre-registered configuration (EXP-02).

---

## 8. Investor risk profile → policy parameters

Risk **tolerance** is the willingness to take risk, measured by a questionnaire. Risk **capacity** is the ability to bear losses, from objective facts: horizon, liquidity needs, income stability, emergency fund, and loss capacity relative to wealth. The profile class is

$$\text{class} = \min(\text{tolerance class},\ \text{capacity class})$$

This "lower of" approach follows suitability practice; see `docs/REFERENCES.md`, CFA Institute. Conflicts are reported (`docs/INTELLIGENCE_DESIGN.md` §3.4).

The table below is a set of **Quantara policy assumptions** (ADR-025). It is not an industry standard. It is editable by a `knowledge_engineer` with version control.

| Class | Label | Target vol band | Max drawdown tolerance (informational) | λ (risk aversion, O3) | Equity max | Crypto max | Single-stock max | Min cash/T-bills |
|---|---|---|---|---|---|---|---|---|
| 1 | Conservative | ≤ 6% | ~10% | 10 | 30% | 0% | 5% | 10% |
| 2 | Moderately conservative | 5–9% | ~15% | 6 | 50% | 0% | 7.5% | 5% |
| 3 | Balanced | 8–12% | ~25% | 4 | 70% | 3% | 10% | 2% |
| 4 | Growth | 11–16% | ~35% | 2.5 | 90% | 5% | 15% | 0% |
| 5 | Aggressive | 14–22% | ~50% | 1.5 | 100% | 10% | 20% | 0% |

- These bands are inputs to rules (mismatch detection) and to optimisation constraints.
- Users can tighten constraints. Loosening beyond their class creates a warning and a recorded override decision. It is never silent.

---

## 9. Multi-criteria comparison (Should, P8)
Candidate portfolios are compared on these criteria:
- expected return (estimate)
- volatility
- CVaR
- MDD (backtest)
- diversification ratio
- turnover
- profile fit, measured as the distance to the target vol band

Methods:
- **TOPSIS** with user-adjustable weights (Hwang & Yoon 1981).
- **Pareto-dominance flags.**

The method is shown, along with sensitivity to the weights.

---

## 10. Numerical tolerances and reproducibility
- **Float64 throughout.**
- **Weight rounding for display:** 0.1%.
- **Internal sum check:** |Σw − 1| ≤ 1e−8.
- **Solver tolerances:** Clarabel defaults, tightened to 1e−8 for the tests.
- **Determinism:**
  - Seeded RNG for bootstrap and local search.
  - Results record: library versions, solver, seed, data snapshot hash, and parameter set. This makes every result reproducible from its decision record (`docs/GOVERNANCE.md` §4).

## 11. Known limitations (shown in the UI's "Model limitations" panels)
1. Mean–variance is a single-period model with second-moment risk only. It ignores fat tails and skew. VaR and CVaR partially compensate.
2. Expected-return estimates are dominated by noise. Shrinkage reduces but does not remove this.
3. Correlations are unstable and rise in crises. Scenarios understate joint tail risk.
4. Data covers 2016+ for most stocks on free plans, so stock-level crisis analysis is limited.
5. The ETF proxies for indices include fees and tracking error.
6. Taxes, FX for non-USD investors, bid/ask spreads beyond the cost assumption, and market impact are not modelled.
7. Nothing in Quantara is investment advice. It is an academic decision-support tool.
8. On the free data stack, some stocks outside the in-use set may have price-return series only (ADR-030). Those results are labelled, and they understate expected returns by roughly each stock's dividend yield.
