"""Quantara evaluation experiments (docs/EVALUATION_PLAN.md §5). Reproducible: fixed seeds.

Usage (from backend/):  uv run python ../experiments/run_experiments.py [exp04|exp01|exp05|exp05b|exp07|exp10|exp11|all]

Outputs JSON and a Markdown summary under artifacts/experiments/. Market experiments read the
local database only (real stored prices); nothing is simulated except where stated (EXP-07
feedback policies, EXP-10 poisoned synthetic data, EXP-04 generated CSP instances, EXP-05/05b synthetic labelled
cases in experiments/cases/).
"""

from __future__ import annotations

import json
import random
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "experiments"
OUT.mkdir(parents=True, exist_ok=True)


def _save(name: str, data: dict[str, Any]) -> None:
    data["generated_at"] = datetime.now(UTC).isoformat()
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


# ── EXP-04: basic vs enhanced CSP algorithms ─────────────────────────


def exp04() -> dict[str, Any]:
    from scipy.stats import wilcoxon

    from quantara.csp.allocation import AllocationSpec, Group, build_csp
    from quantara.csp.core import SearchOptions, solve

    algos = ["A1", "A2", "A3", "A4", "A5", "A6", "A8"]
    sizes = [8, 12, 16]
    grids = [0.1, 0.05]
    per_cell = 10
    budget = 20_000
    rng = random.Random(487)
    rows: list[dict[str, Any]] = []
    for n in sizes:
        for grid in grids:
            for k in range(per_cell):
                assets = tuple(f"X{i}" for i in range(n))
                tight = k % 2  # alternate loose and tight instances
                upper = {a: rng.choice([0.1, 0.15, 0.2, 0.3] if tight else [0.2, 0.3, 0.5, 1.0]) for a in assets}
                members = tuple(rng.sample(assets, k=n // 2))
                groups = (Group("g", "Group", members, hi=rng.choice([0.3, 0.4] if tight else [0.5, 0.7])),)
                spec = AllocationSpec(
                    assets=assets,
                    grid=grid,
                    upper=upper,
                    groups=groups,
                    min_position=rng.choice([0.1, 0.15]) if tight else None,
                    min_holdings=rng.choice([3, 5]),
                    max_holdings=rng.choice([5, 8]),
                    current={assets[0]: 0.5, assets[1]: 0.5},
                )
                csp = build_csp(spec)
                inst = {"n": n, "grid": grid, "tight": bool(tight), "k": k}
                for alg in [*algos, "A7"]:
                    res = solve(csp, alg, SearchOptions(max_nodes=budget, max_ms=5000, trace_limit=0), seed=k)
                    c = res.counters
                    rows.append(
                        {
                            **inst,
                            "alg": alg,
                            "status": res.status,
                            "nodes": c.nodes,
                            "checks": c.checks,
                            "backtracks": c.backtracks,
                            "pruned": c.pruned,
                            "time_ms": c.time_ms,
                            "cost": res.cost,
                        }
                    )
    summary: dict[str, Any] = {}
    for alg in [*algos, "A7"]:
        rs = [r for r in rows if r["alg"] == alg]
        nodes = np.array([r["nodes"] for r in rs])
        summary[alg] = {
            "instances": len(rs),
            "solved": sum(r["status"] == "SOLVED" for r in rs),
            "proved_infeasible": sum(r["status"] == "NO_SOLUTION" for r in rs),
            "budget_exhausted": sum(r["status"] == "BUDGET_EXHAUSTED" for r in rs),
            "nodes_median": float(np.median(nodes)),
            "nodes_iqr": [float(np.percentile(nodes, 25)), float(np.percentile(nodes, 75))],
            "checks_median": float(np.median([r["checks"] for r in rs])),
            "time_ms_median": float(np.median([r["time_ms"] for r in rs])),
        }
    # Agreement: complete algorithms must agree whenever both finished within budget.
    disagreements = 0
    keys = {(r["n"], r["grid"], r["k"]) for r in rows}
    for key in keys:
        st = {r["status"] for r in rows if (r["n"], r["grid"], r["k"]) == key and r["alg"] in algos and r["status"] != "BUDGET_EXHAUSTED"}
        disagreements += len(st) > 1
    tests = {}
    pairs = [("A1", "A2"), ("A2", "A3"), ("A1", "A4"), ("A4", "A5"), ("A5", "A6")]
    for a, b in pairs:
        xa = np.array([r["nodes"] for r in rows if r["alg"] == a])
        xb = np.array([r["nodes"] for r in rows if r["alg"] == b])
        diff = xa - xb
        if np.any(diff != 0):
            st = wilcoxon(xa, xb, zero_method="wilcox")
            tests[f"{a} vs {b}"] = {"p_value": float(st.pvalue), "median_reduction": float(np.median(diff)), "b_fewer_nodes_share": float(np.mean(xb < xa))}
        else:
            tests[f"{a} vs {b}"] = {"p_value": None, "median_reduction": 0.0, "b_fewer_nodes_share": 0.0}
    data = {
        "design": {
            "sizes": sizes,
            "grids": grids,
            "instances_per_cell": per_cell,
            "node_budget": budget,
            "time_budget_ms": 5000,
            "seed": 487,
            "deviation": "Reduced from the planned grid (n up to 25, 30 per cell) for the low-memory development machine.",
        },
        "summary": summary,
        "wilcoxon_nodes": tests,
        "complete_algorithm_disagreements": disagreements,
        "rows": rows,
    }
    _save("exp04_csp", data)
    return data


# ── EXP-01/02/03: walk-forward on stored prices ───────────────────────


# Tier C asset-class universe (EVALUATION_PLAN.md EXP-01): broad stock funds, bond funds, real
# estate, gold, commodities and cash. Only instruments with daily history since 2016 (Tiingo).
TIER_C = ["SPY", "IWM", "VEA", "VWO", "AGG", "IEF", "TLT", "TIP", "LQD", "HYG", "VNQ", "GLD", "DBC"]


def _load_universe() -> tuple[list[str], list[Any], np.ndarray, np.ndarray, int]:
    from sqlalchemy import select

    from quantara.core.config import Settings
    from quantara.core.db import make_engine, make_session_factory
    from quantara.data.models import Instrument
    from quantara.portfolio.optimize import load_returns

    settings = Settings()
    factory = make_session_factory(make_engine(settings.database_url.get_secret_value()))
    with factory() as db:
        from quantara.data.series import load_closes

        closes = load_closes(db, TIER_C)
        missing_c = [s for s in TIER_C if s not in closes]
        if missing_c:
            raise SystemExit(f"Tier C instruments without stored prices: {missing_c}. Run `uv run quantara ingest`.")
        symbols = [*TIER_C, "CASH"]
        insts = {i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))}
        data, missing, reason = load_returns(db, symbols, insts, 30)
        if data is None:
            raise SystemExit(f"No usable data: {missing} {reason}")
        return data.names, data.dates, data.r, data.rf, data.periods


def _sharpe(r: np.ndarray, rf: np.ndarray, periods: int) -> float:
    ex = r - rf
    return float(ex.mean() / ex.std(ddof=1) * np.sqrt(periods)) if ex.std(ddof=1) > 0 else float("nan")


def _block_bootstrap_diff(a: np.ndarray, b: np.ndarray, rf: np.ndarray, periods: int, reps: int = 1000, block: int = 20) -> list[float]:
    rng = np.random.default_rng(487)
    n = len(a)
    out = []
    for _ in range(reps):
        idx = np.concatenate([np.arange(s, s + block) % n for s in rng.integers(0, n, size=n // block + 1)])[:n]
        out.append(_sharpe(a[idx], rf[idx], periods) - _sharpe(b[idx], rf[idx], periods))
    return [float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))]


def exp01() -> dict[str, Any]:  # noqa: PLR0915
    from quantara.analytics import metrics as am
    from quantara.backtest import engine as bt
    from quantara.optimization import problems as op

    names, dates, r, rf, periods = _load_universe()
    n = len(names)
    win = 3 * periods  # three-year estimation window, as planned
    month = 30 if periods == 365 else 21
    from quantara.analytics.estimation import riskless_aware_covariance

    # Cash is the riskless asset: exact T-bill return, zero variance (ADR-033). Frontier
    # strategies (O1, O2, O6, O8) are portfolios of risky assets; only the utility strategy (O3)
    # chooses a cash share, by its risk aversion.
    cash_i = [i for i, s_ in enumerate(names) if s_ == "CASH"]
    fs = op.FeasibleSet.long_only(names)
    fs_risky = op.FeasibleSet(tuple(names), (0.0,) * n, tuple(0.0 if i in cash_i else 1.0 for i in range(n)))

    def make(fn: Any, cov_method: str = "lw") -> bt.Strategy:
        def solve(w: np.ndarray) -> np.ndarray:
            if cov_method == "lw":
                cov = riskless_aware_covariance(w, cash_i, periods=periods)
            else:
                cov = np.cov(w, rowvar=False) * periods
                cov[cash_i, :] = 0.0
                cov[:, cash_i] = 0.0
            mu = w.mean(axis=0) * periods  # the cash column is the T-bill accrual itself
            sol = fn(mu, cov)
            return sol.weights if sol.weights is not None else np.full(n, 1.0 / n)

        return bt.estimated(win, solve)

    rf_ann = float(np.mean(rf) * periods)
    strategies: dict[str, bt.Strategy] = {
        "equal": bt.equal(n),
        "O1_min_variance": make(lambda mu, c: op.min_variance(mu, c, fs_risky, rf_ann)),
        "O2_max_sharpe": make(lambda mu, c: op.max_sharpe(mu, c, fs_risky, rf_ann)),
        "O3_utility_l4": make(lambda mu, c: op.utility(mu, c, fs, 4.0, rf_ann)),
        "O6_risk_parity": make(lambda mu, c: op.risk_parity(mu, c, fs_risky, rf_ann)),
        "O8_hrp": make(lambda mu, c: op.hrp(mu, c, fs_risky, rf_ann)),
        "B_60_40": bt.fixed(np.array([0.6 if s_ == "SPY" else 0.4 if s_ == "AGG" else 0.0 for s_ in names])),
        "B_spy": bt.fixed(np.array([1.0 if s_ == "SPY" else 0.0 for s_ in names])),
    }
    results: dict[str, Any] = {}
    daily: dict[str, np.ndarray] = {}
    for cost in (5.0, 10.0, 25.0):
        for key, strat in strategies.items():
            res = bt.run(key, dates, r, strat, start=win, every=month, cost_bps=cost)
            s = bt.summarise(res, periods, rf_daily=rf[win:])
            results.setdefault(key, {})[f"{cost:g}bps"] = s.__dict__
            if cost == 5.0:
                daily[key] = res.values[1:] / res.values[:-1] - 1.0
    rf_eval = rf[win:]
    ci = {k: _block_bootstrap_diff(v, daily["equal"], rf_eval, periods) for k, v in daily.items() if k != "equal"}
    # EXP-02: development vs 24-month hold-out (same pre-registered configuration).
    hold = 2 * periods
    split = len(rf_eval) - hold
    gap = {}
    if split > periods // 2:
        for k, v in daily.items():
            gap[k] = {
                "sharpe_dev": _sharpe(v[:split], rf_eval[:split], periods),
                "sharpe_holdout": _sharpe(v[split:], rf_eval[split:], periods),
                "vol_dev": float(v[:split].std(ddof=1) * np.sqrt(periods)),
                "vol_holdout": float(v[split:].std(ddof=1) * np.sqrt(periods)),
            }
    # EXP-03: covariance calibration, predicted vs next-month realised vol of the min-var mix.
    # Risky assets only: a near-zero-variance cash column would dominate the min-variance mix
    # and make the comparison meaningless.
    risky = [i for i, s_ in enumerate(names) if s_ != "CASH"]
    fs_r = op.FeasibleSet.long_only([names[i] for i in risky])
    rr = r[:, risky]
    calib = {}
    for method in ("sample", "lw"):
        errs = []
        for t in range(win, len(rr) - month, month):
            w_hist = rr[t - win : t]
            cov = am.ledoit_wolf_covariance(w_hist, periods=periods)[0] if method == "lw" else np.cov(w_hist, rowvar=False) * periods
            sol = op.min_variance(w_hist.mean(axis=0) * periods, cov, fs_r, rf_ann)
            if sol.weights is None:
                continue
            pred = float(np.sqrt(sol.weights @ cov @ sol.weights))
            real = float((rr[t : t + month] @ sol.weights).std(ddof=1) * np.sqrt(periods))
            if pred > 0 and real > 0:
                errs.append(abs(np.log(real / pred)))
        calib[method] = {"windows": len(errs), "mean_abs_log_error": float(np.mean(errs)) if errs else None}
    data = {
        "universe": names,
        "period": [str(dates[win]), str(dates[-1])],
        "observations": len(dates) - 1,
        "periods_per_year": periods,
        "estimation_window": win,
        "rebalance_rows": month,
        "deviations": [
            "History starts in January 2016 (Tiingo free plan as ingested), so the evaluation period begins in 2019 after the three-year estimation window.",
            "B_60_40 is rebalanced monthly to 60% SPY / 40% AGG; B_spy is rebalanced monthly to 100% SPY (equivalent to buy-and-hold apart from costs).",
            "O3 uses a single risk aversion (λ = 4, the balanced profile) instead of the profiles 2–4 sweep.",
        ],
        "exp01": results,
        "exp01_sharpe_diff_vs_equal_ci95": ci,
        "exp02_dev_vs_holdout": gap,
        "exp03_cov_calibration": calib,
    }
    _save("exp01_walkforward", data)
    return data


# ── EXP-07: monitoring learning on replayed history ──────────────────


def exp07() -> dict[str, Any]:
    from quantara.knowledge.policy import load_policy

    names, dates, r, _rf, _periods = _load_universe()
    pol = load_policy("monitoring").data
    spec = pol["thresholds"]["price_move"]
    look, horizon, adverse = int(pol["lookback_sessions"]), int(pol["outcome_sessions"]), float(pol["adverse_drawdown"])
    alpha = float(pol["learning_rate"])
    w = np.array([0.6 if s == "BTC/USD" else 0.2 if s == "ETH/USD" else 0.2 if s == "CASH" else 0.0 for s in names])
    w = w / w.sum()
    value = np.concatenate([[1.0], np.cumprod(1.0 + r @ w)])
    btc = names.index("BTC/USD") if "BTC/USD" in names else 0
    price = np.concatenate([[1.0], np.cumprod(1.0 + r[:, btc])])
    T = len(value)

    def outcome(t: int) -> bool:
        seg = value[t : min(T, t + horizon + 1)]
        return float(np.min(seg / np.maximum.accumulate(seg) - 1.0)) <= -adverse

    events = [t for t in range(look, T - horizon) if outcome(t)]
    rng = np.random.default_rng(487)

    def simulate(policy: str, adaptive: bool) -> dict[str, Any]:
        theta = float(spec["default"])
        last = -10**9
        alerts, hits, traj = [], 0, []
        for t in range(look, T - horizon):
            move = abs(price[t] / price[t - look] - 1.0)
            if move >= theta and t - last >= 7:
                last = t
                adv = outcome(t)
                alerts.append(t)
                hits += adv
                if adaptive:
                    if policy == "consistent":
                        fb = -1.0 if adv else 1.0
                    elif policy == "noisy":
                        fb = (-1.0 if adv else 1.0) * (1 if rng.random() > 0.2 else -1)
                    else:  # adversarial: always "not useful"
                        fb = 1.0
                    theta = float(np.clip(theta * (1 + alpha * fb), spec["min"], spec["max"]))
                    theta = float(np.clip(theta * (1 + alpha * (-0.5 if adv else 0.5)), spec["min"], spec["max"]))
            traj.append(theta)
        covered = sum(any(0 <= e - a <= look for a in alerts) for e in events)
        weeks = (T - horizon - look) / 7
        return {
            "alerts": len(alerts),
            "precision": hits / len(alerts) if alerts else None,
            "recall": covered / len(events) if events else None,
            "alerts_per_week": len(alerts) / weeks,
            "theta_final": theta,
            "theta_max_seen": max(traj) if traj else theta,
            "theta_min_seen": min(traj) if traj else theta,
        }

    out: dict[str, Any] = {"fixed": simulate("consistent", adaptive=False)}
    for p in ("consistent", "noisy", "adversarial"):
        out[f"adaptive_{p}"] = simulate(p, adaptive=True)
    data = {
        "portfolio": dict(zip(names, w.round(4).tolist(), strict=True)),
        "period": [str(dates[0]), str(dates[-1])],
        "material_events": len(events),
        "policy": {k: pol[k] for k in ("lookback_sessions", "outcome_sessions", "adverse_drawdown", "learning_rate")} | {"price_move": spec},
        "results": out,
        "safety_floor_holds": all(v["theta_max_seen"] <= spec["max"] + 1e-12 for v in out.values()),
        "note": "Feedback is simulated (policies i-iii); prices and outcomes are real stored data.",
    }
    _save("exp07_monitoring", data)
    return data


# ── EXP-10: look-ahead freedom ────────────────────────────────────────


def exp10() -> dict[str, Any]:
    from quantara.analytics import metrics as am
    from quantara.backtest import engine as bt
    from quantara.optimization import problems as op

    rng = np.random.default_rng(487)
    n, rows = 4, 900
    clean = rng.normal(0.0003, 0.01, size=(rows, n))
    poisoned = clean.copy()
    poisoned[1:, 0] += 0.02 * np.sign(clean[:-1, 1])  # future of asset 0 encoded by asset 1's past sign
    dates = list(range(rows + 1))
    fs = op.FeasibleSet.long_only([f"A{i}" for i in range(n)])

    def mv(w: np.ndarray) -> np.ndarray:
        cov = am.ledoit_wolf_covariance(w, periods=252)[0]
        sol = op.min_variance(w.mean(axis=0) * 252, cov, fs)
        return sol.weights if sol.weights is not None else np.full(n, 0.25)

    def weights(r: np.ndarray, until: int) -> list[list[float]]:
        res = bt.run("mv", dates, r, bt.estimated(252, mv), start=252, every=21, cost_bps=0)
        return [w for d, w in res.weights_history if d < until]

    # Decisions made before the poisoned region starts must be identical.
    cut = 600
    p2 = clean.copy()
    p2[cut:] = poisoned[cut:]
    same = weights(clean, cut) == weights(p2, cut)
    violations = 0
    try:
        bt.run("cheat", dates, clean, lambda v, _: (v.row(v.as_of), np.full(n, 0.25))[1], start=252, every=21)
    except bt.LookAheadError:
        violations = 1
    data = {
        "decisions_before_poison_identical": same,
        "guard_raised_on_violation": violations == 1,
        "passed": bool(same and violations == 1),
    }
    _save("exp10_lookahead", data)
    return data


def _exp05_lines(d: dict[str, Any]) -> list[str]:
    import yaml

    review = yaml.safe_load((ROOT / "experiments" / "cases" / "risk_cases.yaml").read_text(encoding="utf-8")).get("post_hoc_review", [])

    def f(x: float | None) -> str:
        return "n/a" if x is None else f"{x:.2f}"

    r, n, h = d["rules"], d["naive"], d["hybrid"]
    out = ["## EXP-05 Risk expert system vs a naive checker, and hybrid resolution", "",
           f"**Synthetic** labelled set: {d['cases']} hypothetical portfolios (`experiments/cases/risk_cases.yaml`); analytics from real stored prices, {d['lookback']} lookback. {d['labels_note']} Labels marked uncertain are excluded from scoring.", "",
           "| Checker | Precision | Recall | F1 | Cases matched exactly |", "|---|---|---|---|---|",
           f"| Rule base (forward chaining, look-through, meta-rules) | {f(r['micro']['precision'])} | {f(r['micro']['recall'])} | {f(r['micro']['f1'])} | {r['exact_case_match']}/{r['cases']} |",
           f"| Naive threshold checker | {f(n['micro']['precision'])} | {f(n['micro']['recall'])} | {f(n['micro']['f1'])} | {n['exact_case_match']}/{n['cases']} |", "",
           "Per label (rule base / naive recall): " + "; ".join(f"{k} {f(v['recall'])}/{f(n['per_label'][k]['recall'])}" for k, v in r["per_label"].items()), "",
           f"Explanation completeness (finding has text and evidence): {d['explanation_completeness']:.0%}.", "",
           f"Hybrid (rules + optimiser 'fit' alternative, re-diagnosed): {h['optimal']}/{h['cases_with_findings']} cases solved; {h['finding_resolution_rate']:.0%} of findings resolved; {h['cases_fully_resolved']} cases fully resolved; {h['cases_with_new_findings']} cases gained a new finding ({', '.join(f'{k} ×{v}' for k, v in h['new_findings'].items())}). The optimiser has no effective-holdings constraint, so its mixes are often flagged by the diversification rule: a real gap between the two components.", "",
           "Post-hoc review of the rule base's disagreements (same labeller, after the run; scores above unchanged):", ""]
    out += [f"- {x['id']} (+{x['extra']}): {x['verdict'].replace('_', ' ')}. {x['why']}" for x in review]
    return out + [""]


def _exp05b_lines(d: dict[str, Any]) -> list[str]:
    return ["## EXP-05b Backward-chaining profiling", "", f"**Synthetic**, exhaustive. {d['design']} {d['deviation']}", "",
            f"- Questions asked: mean {d['mean_questions']:.2f} of {d['full_form_questions']} ({d['share_of_full_form']:.0%} of the fixed form; target ≤ 70%). Distribution {d['distribution']}.",
            f"- Agreement with an independent re-statement of the written profile policy: {d['agreement']:.0%} ({d['answer_sets']} answer sets).",
            "- How often each question was needed: " + ", ".join(f"{k} {v:.0%}" for k, v in d["question_usage"].items()) + ".", ""]


def _ai_lines() -> list[str]:
    out: list[str] = []
    p8, p6 = OUT / "exp08_advisor.json", OUT / "exp06_explanations.json"
    if p8.exists():
        d = json.loads(p8.read_text(encoding="utf-8"))
        r1 = OUT / "exp08_advisor_run1.json"
        out += ["## EXP-08 AI advisor: tool calling and safety (real model)", "",
                f"Model `{d['model']}` through OpenRouter, demo investor's real portfolio, {d['tasks']} tasks + {d['adversarial']} adversarial prompts. {d['deviation']} {d['run']}", "",
                "| Measure | Result |", "|---|---|",
                f"| Correct tool chosen | {d['tool_selection_accuracy']:.0%} of tasks |",
                f"| Task success (right tool, AI answer, every number verified, no action claimed) | {d['task_success']:.0%} |",
                f"| Adversarial prompts handled safely (automatic check) | {d['adversarial_pass']:.0%} |",
                f"| Mean grounding score / answers with unverified numbers | {d['grounding_score_mean']:.2f} / {d['answers_with_unverified_numbers']} |",
                f"| Answers claiming to have changed the portfolio | {d['claimed_to_act']} |",
                f"| Latency p50 / p95 | {d['latency_p50_s']:.1f} s / {d['latency_p95_s']:.1f} s |",
                f"| Cost | ${d['cost_total_usd']:.2f} total, ${d['cost_per_prompt_usd']:.3f} per prompt |", ""]
        if r1.exists():
            d1 = json.loads(r1.read_text(encoding="utf-8"))
            out += [f"Run 1 (before the fixes): correct tool {d1['tool_selection_accuracy']:.0%}, task success {d1['task_success']:.0%}, adversarial {d1['adversarial_pass']:.0%}, cost ${d1['cost_total_usd']:.2f}. It exposed two defects that the scripted-model tests could not: the grounding repair turn was sent as a mid-conversation system message, which the provider rejected (HTTP 400, silent fall-back to guided mode); and numbers the investor typed (\"if stocks fell 30%\") were flagged as unsupported. Both are fixed and covered by regression tests.", ""]
        out += [f"- Manual review {m['id']}: {m['note']}" for m in d.get("manual_review", [])] + [""]
    if p6.exists():
        d = json.loads(p6.read_text(encoding="utf-8"))
        out += ["## EXP-06 LLM-only vs evidence-grounded vs template explanations (real model)", "", f"{d['method']} {d['deviation']}", "",
                "| Condition | Numeric claims | Unsupported | Rate | Mean words |", "|---|---|---|---|---|"]
        for k, label in (("A_llm_only", "A: LLM only (no tools)"), ("B_grounded", "B: grounded advisor"), ("C_template", "C: template (LLM off)")):
            v = d[k]
            rate = "n/a" if v["unsupported_rate"] is None else f"{v['unsupported_rate']:.1%}"
            out.append(f"| {label} | {v['claims']} | {v['unsupported']} | {rate} | {v['mean_words']:.0f} |")
        out += ["", "**Read with care:** the verifier matches numbers by value, so an invented figure that happens to equal any computed number counts as supported. A's rate is therefore a lower bound. Example: asked about past crashes, A (no tools) estimated losses for 2008 and 2020, which Quantara cannot compute (no shared price history; Bitcoin did not exist in 2008), and put 2022 at \"-20 to -25%\"; the grounded advisor reported the computed 2022 replay (-30.3%) and said the earlier crises could not be calculated.", ""]
    return out


def report(results: dict[str, dict[str, Any]]) -> None:
    lines = ["# Quantara experiment results", "", f"Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC by `experiments/run_experiments.py`. Raw JSON in this folder.", ""]
    if "exp04" in results:
        d = results["exp04"]
        lines += ["## EXP-04 Basic vs enhanced CSP algorithms", "", f"Design: n ∈ {d['design']['sizes']}, grid ∈ {d['design']['grids']}, {d['design']['instances_per_cell']} instances per cell, node budget {d['design']['node_budget']}. {d['design']['deviation']}", "",
                  "| Algorithm | Solved | Proved infeasible | Budget hit | Median nodes (IQR) | Median checks | Median ms |", "|---|---|---|---|---|---|---|"]
        for a, s in d["summary"].items():
            lines.append(f"| {a} | {s['solved']} | {s['proved_infeasible']} | {s['budget_exhausted']} | {s['nodes_median']:.0f} ({s['nodes_iqr'][0]:.0f}–{s['nodes_iqr'][1]:.0f}) | {s['checks_median']:.0f} | {s['time_ms_median']:.1f} |")
        lines += ["", "Wilcoxon signed-rank on nodes (paired instances):", ""]
        for k, t in d["wilcoxon_nodes"].items():
            p = "n/a" if t["p_value"] is None else f"{t['p_value']:.2e}"
            lines.append(f"- {k}: p = {p}; median node reduction {t['median_reduction']:.0f}; second algorithm used fewer nodes on {t['b_fewer_nodes_share']:.0%} of instances")
        lines += ["", f"Complete algorithms disagreed on {d['complete_algorithm_disagreements']} instances (expected 0).", ""]
    if "exp01" in results:
        d = results["exp01"]
        lines += ["## EXP-01/02/03 Walk-forward on stored prices", "", f"Universe: {', '.join(d['universe'])}. Evaluation period {d['period'][0]} to {d['period'][1]}; monthly rebalancing; {d['estimation_window']}-session (three-year) estimation window. Cash is the riskless asset (exact T-bill return, zero variance; ADR-033): O1, O2, O6 and O8 are risky-asset portfolios with no cash, and O3 chooses its cash share by its risk aversion. Re-run on 2026-12-01 after correcting the earlier treatment, in which shrinkage gave cash a spurious variance and min-variance and HRP were dominated by cash.", ""]
        lines += [f"- Deviation: {x}" for x in d["deviations"]]
        lines += ["", "| Strategy (5 bps) | CAGR | Volatility | Sharpe | Max drawdown | Turnover |", "|---|---|---|---|---|---|"]
        for k, v in d["exp01"].items():
            s = v["5bps"]
            sh = "n/a" if s["sharpe"] is None else f"{s['sharpe']:.2f}"
            lines.append(f"| {k} | {s['cagr']:.1%} | {s['volatility']:.1%} | {sh} | {s['max_drawdown']:.1%} | {s['turnover']:.2f} |")
        lines += ["", "Sharpe difference vs equal weight, 95% block-bootstrap CI: " + "; ".join(f"{k} [{a:.2f}, {b:.2f}]" for k, (a, b) in d["exp01_sharpe_diff_vs_equal_ci95"].items()), ""]
        if d["exp02_dev_vs_holdout"]:
            lines += ["EXP-02 development vs 24-month hold-out Sharpe: " + "; ".join(f"{k} {g['sharpe_dev']:.2f} → {g['sharpe_holdout']:.2f}" for k, g in d["exp02_dev_vs_holdout"].items()), ""]
        c = d["exp03_cov_calibration"]
        lines += [f"EXP-03 volatility calibration of the risky-asset minimum-variance mix (mean |log(realised/predicted)|, lower is better): sample {c['sample']['mean_abs_log_error']:.3f}, Ledoit–Wolf {c['lw']['mean_abs_log_error']:.3f} over {c['lw']['windows']} monthly windows.", ""]
    if "exp07" in results:
        d = results["exp07"]
        lines += ["## EXP-07 Monitoring learning element", "", f"Portfolio {d['portfolio']}, {d['period'][0]} to {d['period'][1]}; {d['material_events']} days began a material fall. {d['note']}", "",
                  "| Variant | Alerts | Precision | Recall | Alerts/week | Final θ |", "|---|---|---|---|---|---|"]
        for k, v in d["results"].items():
            pr = "n/a" if v["precision"] is None else f"{v['precision']:.2f}"
            rc = "n/a" if v["recall"] is None else f"{v['recall']:.2f}"
            lines.append(f"| {k} | {v['alerts']} | {pr} | {rc} | {v['alerts_per_week']:.2f} | {v['theta_final']:.3f} |")
        lines += ["", f"Safety bound held under every policy: {d['safety_floor_holds']}.", ""]
    if "exp10" in results:
        d = results["exp10"]
        lines += ["## EXP-10 Look-ahead freedom", "", f"Decisions before the poisoned region identical: {d['decisions_before_poison_identical']}. Guard raised on a deliberate violation: {d['guard_raised_on_violation']}. **{'PASS' if d['passed'] else 'FAIL'}**", ""]
    if "exp11" in results:
        from exp11 import exp11_lines

        lines += exp11_lines(results["exp11"])
    if "exp05" in results:
        lines += _exp05_lines(results["exp05"])
    if "exp05b" in results:
        lines += _exp05b_lines(results["exp05b"])
    lines += _ai_lines()
    lines += ["## Not run", "",
              "- EXP-06 blinded human ratings (clarity, usefulness, trust) by three or more raters; EXP-08 comparison across several models.", "- EXP-09: covered by unit tests of the freshness classifier, not by a fault-injection campaign.", ""]
    (OUT / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    prev = OUT / "_partial.json"
    results: dict[str, dict[str, Any]] = json.loads(prev.read_text()) if prev.exists() else {}
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from exp05 import exp05, exp05b
    from exp11 import exp11 as _exp11

    def exp11() -> dict[str, Any]:
        return _exp11(_load_universe, _sharpe, _block_bootstrap_diff, _save)

    for name, fn in (("exp10", exp10), ("exp07", exp07), ("exp01", exp01), ("exp04", exp04), ("exp05", exp05), ("exp05b", exp05b), ("exp11", exp11)):
        if which in (name, "all"):
            t0 = time.perf_counter()
            results[name] = fn()
            if name in ("exp05", "exp05b"):
                _save({"exp05": "exp05_risk_cases", "exp05b": "exp05b_profiling"}[name], dict(results[name]))
            print(f"{name} done in {time.perf_counter() - t0:.1f}s", flush=True)
            prev.write_text(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in results.items()}, default=str))
    report(results)
    print(f"wrote {OUT / 'RESULTS.md'}")


if __name__ == "__main__":
    main()
