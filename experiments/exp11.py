"""EXP-11: expected-return estimators in a walk-forward test (docs/EVALUATION_PLAN.md §5).

Question: does the asset-class prior with a Bayesian blend (estimation policy 2.0.0, ADR on priors)
give better out-of-sample portfolios and less error-prone return estimates than the naive historical
mean and the previous James-Stein equal-Sharpe shrinkage?

Design (pre-registered here, run once):
* Universe and window as EXP-01: Tier C ETFs + CASH, three-year estimation window, monthly
  rebalancing, 10 bps one-way costs, Ledoit-Wolf covariance with cash given exactly.
* Point in time: at each decision row the strategy sees only returns strictly before it
  (backtest PITView with the look-ahead guard), and the cash rate and Treasury yields are the
  latest stored FRED H.15 observation strictly before the decision date. Betas to SPY use the same
  window. Policy parameters are today's policy file (estimation 2.0.0); they were chosen before
  this run, but not before the period tested, which is stated as a limitation.
* Estimators (risky assets only; cash is the T-bill accrual):
  H   historical mean of the window;
  JS  positive-part James-Stein toward the equal-Sharpe target (the previous default);
  CP  class prior (CAPM beta to SPY for equity and real estate, matching Treasury yield for bonds,
      cash rate for commodities) blended with history by precision (the current default).
* Strategies per estimator: O2 maximum Sharpe (risky assets) and O3 utility with lambda = 4 (may
  hold cash). Same covariance for all: only the expected returns differ.
* Measures: out-of-sample Sharpe, volatility, largest fall, turnover; 95% block-bootstrap interval
  of the Sharpe difference vs H; return-forecast error against the next 12 months' realised
  annualised mean (RMSE, rank correlation); average largest single weight and average weight in
  commodities (the failure that motivated the change: gold dominating the "best fit" mix).
"""

from __future__ import annotations

from bisect import bisect_left
from typing import Any

import numpy as np


def exp11(load_universe: Any, sharpe: Any, bootstrap: Any, save: Any) -> dict[str, Any]:  # noqa: PLR0915
    import yaml
    from sqlalchemy import select

    from quantara.analytics.estimation import james_stein_means, riskless_aware_covariance
    from quantara.analytics.priors import PriorSpec, bayes_blend, capm_betas, class_prior, tau_for
    from quantara.backtest import engine as bt
    from quantara.core.config import Settings
    from quantara.core.db import make_engine, make_session_factory
    from quantara.data.models import Instrument, RateObservation
    from quantara.optimization import problems as op

    names, dates, r, rf, periods = load_universe()
    n = len(names)
    win = 3 * periods
    month = 30 if periods == 365 else 21
    cash_i = [i for i, s in enumerate(names) if s == "CASH"]
    risky = [i for i in range(n) if i not in cash_i]
    rsk = [names[i] for i in risky]
    spy = rsk.index("SPY")

    from pathlib import Path

    pol = yaml.safe_load((Path(__file__).resolve().parents[1] / "backend" / "knowledge" / "policies" / "estimation.yaml").read_text(encoding="utf-8"))
    spec = PriorSpec(
        equity_risk_premium=float(pol["equity_risk_premium"]),
        commodity_premium=float(pol["commodity_premium"]),
        crypto_premium=float(pol["crypto_premium"]),
        tau={k: float(v) for k, v in pol["tau"].items()},
        tau_default=float(pol["tau_default"]),
    )
    ymap: dict[str, str] = {str(k): str(v) for k, v in pol["bond_yield_series"].items()}

    settings = Settings()
    factory = make_session_factory(make_engine(settings.database_url.get_secret_value()))
    with factory() as db:
        classes = {i.symbol: i.asset_class for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(rsk)))}
        series: dict[str, tuple[list[Any], list[float]]] = {}
        for sid in {"DGS3MO", *ymap.values()}:
            rows = db.execute(
                select(RateObservation.obs_date, RateObservation.value_pct)
                .where(RateObservation.series_id == sid)
                .order_by(RateObservation.obs_date)
            ).all()
            series[sid] = ([x[0] for x in rows], [float(x[1]) / 100.0 for x in rows])
    cls = [classes[s] for s in rsk]
    tau = tau_for(cls, spec)

    def rate_before(sid: str, d: Any) -> float | None:
        ds, vs = series.get(sid, ([], []))
        k = bisect_left(ds, d) - 1  # strictly before the decision date
        return vs[k] if k >= 0 else None

    def estimates(window: np.ndarray, as_of: int) -> dict[str, np.ndarray]:
        x = window[:, risky]
        years = len(x) / periods
        hist = x.mean(axis=0) * periods
        sd = x.std(axis=0, ddof=1) * np.sqrt(periods)
        d = dates[as_of]
        rf_now = rate_before("DGS3MO", d)
        rf_pit = rf_now if rf_now is not None else float(window[:, cash_i[0]].mean() * periods)
        js, _ = james_stein_means(hist, sd, years, rf_pit)
        betas = [float(b) for b in capm_betas(x, x[:, spy])]
        yields = {s: rate_before(ymap[s], d) if s in ymap else None for s in rsk}
        prior, _ = class_prior(rsk, cls, betas, rf_pit, yields, spec)
        cp, _ = bayes_blend(hist, prior, sd, years, tau)
        return {"H": hist, "JS": js, "CP": cp, "_rf": np.array([rf_pit])}

    fs = op.FeasibleSet.long_only(names)
    fs_risky = op.FeasibleSet(tuple(names), (0.0,) * n, tuple(0.0 if i in cash_i else 1.0 for i in range(n)))
    log: dict[str, list[tuple[int, np.ndarray]]] = {}
    forecasts: dict[str, dict[int, np.ndarray]] = {"H": {}, "JS": {}, "CP": {}}
    fallbacks: dict[str, int] = {}

    def make(est: str, kind: str) -> bt.Strategy:
        key = f"{kind}_{est}"

        def strat(view: bt.PITView, _: np.ndarray) -> np.ndarray:
            w = view.window(win)
            e = estimates(w, view.as_of)
            forecasts[est][view.as_of] = e[est]
            mu = np.zeros(n)
            mu[risky] = e[est]
            mu[cash_i] = float(e["_rf"][0])
            cov = riskless_aware_covariance(w, cash_i, periods=periods)
            rf_pit = float(e["_rf"][0])
            sol = op.max_sharpe(mu, cov, fs_risky, rf_pit) if kind == "O2" else op.utility(mu, cov, fs, 4.0, rf_pit)
            if sol.weights is None:
                fallbacks[key] = fallbacks.get(key, 0) + 1
                wts = np.full(n, 1.0 / n)
            else:
                wts = np.clip(sol.weights, 0.0, None)
                wts = wts / wts.sum()
            log.setdefault(key, []).append((view.as_of, wts))
            return wts

        return strat

    cost = 10.0
    results: dict[str, Any] = {}
    daily: dict[str, np.ndarray] = {}
    for kind in ("O2", "O3"):
        for est in ("H", "JS", "CP"):
            key = f"{kind}_{est}"
            res = bt.run(key, dates, r, make(est, kind), start=win, every=month, cost_bps=cost)
            s = bt.summarise(res, periods, rf_daily=rf[win:])
            daily[key] = res.values[1:] / res.values[:-1] - 1.0
            ws = np.array([w for _, w in log[key]])
            comm = [i for i, s_ in enumerate(names) if s_ != "CASH" and classes.get(s_) == "commodity"]
            results[key] = {
                **{k: v for k, v in s.__dict__.items()},
                "rebalances": len(ws),
                "avg_max_weight": float(ws.max(axis=1).mean()),
                "avg_commodity_weight": float(ws[:, comm].sum(axis=1).mean()) if comm else 0.0,
                "avg_cash_weight": float(ws[:, cash_i].sum(axis=1).mean()),
                "solver_fallbacks": fallbacks.get(key, 0),
            }
    rf_eval = rf[win:]
    ci = {k: bootstrap(v, daily[k.split("_")[0] + "_H"], rf_eval, periods) for k, v in daily.items() if not k.endswith("_H")}

    # Forecast accuracy: estimate at each decision vs the realised mean of the next 12 months.
    acc: dict[str, Any] = {}
    for est, rows in forecasts.items():
        errs, ranks = [], []
        for as_of, mu_hat in sorted(rows.items()):
            if as_of + periods > len(r):
                continue
            real = r[as_of : as_of + periods][:, risky].mean(axis=0) * periods
            errs.append(mu_hat - real)
            ra = np.argsort(np.argsort(mu_hat))
            rb = np.argsort(np.argsort(real))
            ranks.append(float(np.corrcoef(ra, rb)[0, 1]))
        e = np.array(errs)
        acc[est] = {
            "decisions": len(errs),
            "rmse": float(np.sqrt(np.mean(e**2))),
            "mean_error": float(np.mean(e)),
            "rank_correlation_mean": float(np.mean(ranks)),
            "rmse_by_asset": {s: float(np.sqrt(np.mean(e[:, k] ** 2))) for k, s in enumerate(rsk)},
        }
    data = {
        "universe": names,
        "classes": classes,
        "period": [str(dates[win]), str(dates[-1])],
        "estimation_window": win,
        "rebalance_rows": month,
        "cost_bps": cost,
        "policy": {"id": pol["policy_id"], "version": pol["version"]},
        "rate_series_coverage": {k: [str(v[0][0]), str(v[0][-1])] if v[0] else None for k, v in series.items()},
        "results": results,
        "sharpe_diff_vs_historical_ci95": ci,
        "forecast_accuracy_next_12m": acc,
        "limitations": [
            "The policy parameters (ERP 5%, tau, zero commodity premium) were set in November 2026, after the period tested; the test is out of sample for the estimates but not for the choice of those parameters.",
            "Bond priors use the Treasury yield of a matching maturity; credit spreads (LQD, HYG) and inflation compensation (TIP) are not added.",
            "One universe (13 ETFs + cash) and one window length; results may differ for single stocks or crypto.",
            "Forecast accuracy compares with the next 12 months' realised mean, which is itself very noisy.",
        ],
    }
    save("exp11_estimators", data)
    return data


def exp11_lines(d: dict[str, Any]) -> list[str]:
    lines = [
        "## EXP-11 Expected-return estimators (walk-forward)",
        "",
        f"Period {d['period'][0]} to {d['period'][1]}, three-year window, monthly rebalancing, {d['cost_bps']:g} bps costs, estimation policy {d['policy']['version']}. Point-in-time cash rate and Treasury yields.",
        "",
        "| Strategy | Sharpe | Volatility | Largest fall | Turnover | Avg largest weight | Avg commodities | Avg cash | Sharpe diff vs H (95% CI) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for k, v in d["results"].items():
        ci = d["sharpe_diff_vs_historical_ci95"].get(k)
        cis = "—" if ci is None else f"[{ci[0]:+.2f}, {ci[1]:+.2f}]"
        sh = "n/a" if v["sharpe"] is None else f"{v['sharpe']:.2f}"
        lines.append(
            f"| {k} | {sh} | {v['volatility']:.1%} | {v['max_drawdown']:.1%} | {v['turnover']:.2f} | {v['avg_max_weight']:.1%} | {v['avg_commodity_weight']:.1%} | {v['avg_cash_weight']:.1%} | {cis} |"
        )
    lines += ["", "| Estimator | Decisions | RMSE vs next 12 months | Mean error | Rank correlation |", "|---|---|---|---|---|"]
    for k, v in d["forecast_accuracy_next_12m"].items():
        lines.append(f"| {k} | {v['decisions']} | {v['rmse']:.1%} | {v['mean_error']:+.1%} | {v['rank_correlation_mean']:+.2f} |")
    lines += ["", "Limitations: " + " ".join(d["limitations"]), ""]
    return lines
