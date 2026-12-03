"""What-if services: hypothetical shocks, historical replays and walk-forward backtests.

Orchestration only: data loading here, mathematics in `quantara.scenarios.engine` and
`quantara.backtest.engine` (pure). Every number comes from stored prices; when data is missing
the result says so instead of substituting anything (CLAUDE.md rule 1).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.analytics import metrics as am
from quantara.analytics.estimation import riskless_aware_covariance
from quantara.backtest import engine as bt
from quantara.core.errors import ErrorCode, QuantaraError
from quantara.core.types import Freshness, Metric, PriceBasis, Source, Unit
from quantara.data.models import Instrument
from quantara.data.series import load_closes, load_risk_free
from quantara.optimization import problems as op
from quantara.portfolio.analytics import CASH
from quantara.portfolio.optimize import load_returns
from quantara.scenarios.engine import EPISODES, propagate_shock, replay

NOT_A_FORECAST = "This is a hypothetical what-if based on past behaviour, not a prediction."


class ShockPreset(BaseModel):
    key: str
    title: str
    text: str
    shocks: dict[str, float]


PRESETS: tuple[ShockPreset, ...] = (
    ShockPreset(
        key="stocks_fall",
        title="US stocks fall 20%",
        text="The S&P 500 (tracked by SPY) drops by a fifth.",
        shocks={"SPY": -0.20},
    ),
    ShockPreset(
        key="tech_fall",
        title="Technology falls 30%",
        text="Large technology companies (tracked by QQQ) drop sharply.",
        shocks={"QQQ": -0.30},
    ),
    ShockPreset(
        key="bonds_fall",
        title="Long-term bonds fall 10%",
        text="Interest rates rise and long-term government bonds (TLT) lose value.",
        shocks={"TLT": -0.10},
    ),
    ShockPreset(
        key="gold_rises",
        title="Gold rises 15%",
        text="Investors move to gold (tracked by GLD).",
        shocks={"GLD": 0.15},
    ),
    ShockPreset(
        key="bitcoin_falls",
        title="Bitcoin falls 50%",
        text="Bitcoin loses half of its value.",
        shocks={"BTC/USD": -0.50},
    ),
    ShockPreset(
        key="crypto_falls",
        title="Crypto falls 40%",
        text="Bitcoin and Ethereum both lose 40%.",
        shocks={"BTC/USD": -0.40, "ETH/USD": -0.40},
    ),
)
PRESET_BY_KEY = {p.key: p for p in PRESETS}


def _bad(msg: str) -> QuantaraError:
    return QuantaraError(ErrorCode.VALIDATION_FAILED, msg, status=400)


def _metric(  # noqa: PLR0917
    value: float | None,
    unit: Unit,
    method: str,
    end: date | None,
    window: str,
    basis: PriceBasis | None,
    reason: str = "Not available.",
    *,
    provider: str = "quantara-scenarios",
) -> Metric:
    if value is None or end is None or not np.isfinite(value):
        return Metric.unavailable(unit, reason)
    return Metric(
        value=float(value),
        unit=unit,
        as_of=end,
        freshness=Freshness.END_OF_DAY,
        source=Source(provider=provider, basis=basis, method=method, window=window),
        return_derived=basis is not None,
    )


def _names(db: Session, symbols: list[str]) -> dict[str, Instrument]:
    return {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))
    }


def _basis(bases: dict[str, PriceBasis]) -> PriceBasis:
    vals = set(bases.values())
    return (
        PriceBasis.SPLIT_DIVIDEND if vals <= {PriceBasis.SPLIT_DIVIDEND} else PriceBasis.SPLIT_ONLY
    )


def _label(insts: dict[str, Instrument], s: str) -> str:
    return insts[s].name if s in insts else s


# ── Hypothetical shocks ───────────────────────────────────────────────


class ShockIn(BaseModel):
    preset: str | None = None
    shocks: dict[str, float] = Field(default_factory=dict)  # custom: symbol → simple return
    lookback: Literal["1Y", "3Y", "5Y"] = "3Y"


class ShockRow(BaseModel):
    symbol: str
    name: str
    weight: float
    shocked: bool
    change: Metric
    low: Metric
    high: Metric
    contribution: Metric


class ShockView(BaseModel):
    available: bool
    unavailable_reason: str | None = None
    title: str
    text: str
    shocks: dict[str, float]
    horizon_days: int | None = None
    start: date | None = None
    end: date | None = None
    portfolio: Metric | None = None
    low: Metric | None = None
    high: Metric | None = None
    rows: list[ShockRow] = Field(default_factory=list)
    trace: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


SHOCK_ASSUMPTIONS = [
    NOT_A_FORECAST,
    "Other investments move with the shocked ones the way they did on average in the period "
    "analysed (conditional normal model on Ledoit–Wolf covariance).",
    "In real crises investments tend to fall together more than usual, so losses can be larger.",
    "The range shown covers 90% of outcomes under the model, not all possible outcomes.",
]


def shock(db: Session, holdings: list[dict[str, Any]], body: ShockIn) -> ShockView:
    if body.preset:
        if body.preset not in PRESET_BY_KEY:
            raise _bad("Unknown scenario.")
        preset = PRESET_BY_KEY[body.preset]
        title, text, shocks = preset.title, preset.text, dict(preset.shocks)
    else:
        if not body.shocks:
            raise _bad("Choose a scenario or describe at least one change.")
        bad = [s for s, v in body.shocks.items() if not -0.95 <= v <= 2.0]
        if bad:
            raise _bad("Each change must be between −95% and +200%.")
        shocks = dict(body.shocks)
        title = "Your scenario"
        text = ", ".join(f"{s} {v:+.0%}" for s, v in shocks.items())
    weights = {h["symbol"]: float(h["weight"]) for h in holdings}
    if not weights:
        raise _bad("This portfolio has no holdings yet.")
    symbols = list(dict.fromkeys([*weights, *shocks]))
    insts = _names(db, symbols)
    unknown = [s for s in symbols if s not in insts]
    if unknown:
        raise _bad(f"Unknown investments: {', '.join(unknown)}.")
    view = ShockView(
        available=False, title=title, text=text, shocks=shocks, assumptions=SHOCK_ASSUMPTIONS
    )
    years = {"1Y": 1, "3Y": 3, "5Y": 5}[body.lookback]
    data, missing, reason = load_returns(db, symbols, insts, years)
    if data is None:
        view.unavailable_reason = reason or (
            "Quantara doesn't have price history yet for "
            + ", ".join(_label(insts, s) for s in missing)
            + ", so this scenario can't be estimated."
        )
        return view
    cov = riskless_aware_covariance(
        data.r, [i for i, s in enumerate(data.names) if s == CASH], periods=1
    )
    horizon = 21 if data.periods == am.TRADING_DAYS else 30
    w = np.array([weights.get(s, 0.0) for s in data.names])
    res = propagate_shock(data.names, cov, w, shocks, horizon_days=horizon)
    start, end = data.dates[0], data.dates[-1]
    window = f"{start:%Y-%m-%d} to {end:%Y-%m-%d}"
    basis = _basis(data.bases)
    meth = "conditional Gaussian shock propagation (FINANCIAL_MODELS §6.1)"

    def m(v: float) -> Metric:
        return _metric(v, Unit.RATIO, meth, end, window, basis)

    view.available = True
    view.horizon_days = horizon
    view.start, view.end = start, end
    view.portfolio = m(res.portfolio)
    view.low = m(res.portfolio - res.portfolio_band)
    view.high = m(res.portfolio + res.portfolio_band)
    view.trace = res.trace
    for i, s in enumerate(data.names):
        if s not in weights:
            continue
        view.rows.append(
            ShockRow(
                symbol=s,
                name=_label(insts, s),
                weight=weights[s],
                shocked=s in shocks,
                change=m(float(res.expected[i])),
                low=m(float(res.expected[i] - res.band[i])),
                high=m(float(res.expected[i] + res.band[i])),
                contribution=m(float(res.contributions[i])),
            )
        )
    view.rows.sort(key=lambda r: r.contribution.value or 0.0)
    return view


# ── Historical replays ────────────────────────────────────────────────


class EpisodeView(BaseModel):
    key: str
    title: str
    text: str
    start: date
    end: date
    available: bool
    unavailable_reason: str | None = None
    total_return: Metric | None = None
    max_drawdown: Metric | None = None
    path: list[tuple[date, float]] = Field(default_factory=list)
    contributions: dict[str, float] = Field(default_factory=dict)


class HistoryView(BaseModel):
    episodes: list[EpisodeView]
    assumptions: list[str]


HISTORY_ASSUMPTIONS = [
    "Shows what your current mix would have done if held unchanged through each period, "
    "using actual past prices. Past events do not repeat exactly.",
    "Periods are shown only when every investment you hold has prices for the whole period; "
    "nothing is filled in or approximated.",
    "Cash earns the 3-month US Treasury rate of the time.",
]


def history(db: Session, holdings: list[dict[str, Any]]) -> HistoryView:  # noqa: PLR0915
    weights = {h["symbol"]: float(h["weight"]) for h in holdings}
    if not weights:
        raise _bad("This portfolio has no holdings yet.")
    priced = [s for s in weights if s != CASH]
    insts = _names(db, list(weights))
    series = load_closes(db, priced)
    rf_pct = load_risk_free(db)
    out: list[EpisodeView] = []
    for ep in EPISODES:
        v = EpisodeView(
            key=ep.key, title=ep.title, text=ep.text, start=ep.start, end=ep.end, available=False
        )
        gaps = []
        for s in priced:
            cs = series.get(s)
            if cs is None or not len(cs.closes):
                gaps.append(f"{_label(insts, s)} has no price history in Quantara yet")
                continue
            first, last = cs.closes.index[0], cs.closes.index[-1]
            if first > ep.start + timedelta(days=7) or last < ep.end:
                gaps.append(f"{_label(insts, s)} prices start in {first:%Y}")
        if CASH in weights and (
            rf_pct.empty or rf_pct.index[0] > ep.start or rf_pct.index[-1] < ep.end
        ):
            gaps.append("the cash interest rate is not available for this period")
        if gaps:
            v.unavailable_reason = "Not available: " + "; ".join(gaps) + "."
            out.append(v)
            continue
        cols: dict[str, pd.Series] = {
            s: series[s].closes[
                (series[s].closes.index >= ep.start) & (series[s].closes.index <= ep.end)
            ]
            for s in priced
        }
        if priced:
            frame = pd.concat(cols, axis=1, join="inner").sort_index()
        else:
            idx = [d for d in rf_pct.index if ep.start <= d <= ep.end]
            frame = pd.DataFrame(index=pd.Index(idx))
        if len(frame) < 2:
            v.unavailable_reason = "Not enough shared trading days in this period."
            out.append(v)
            continue
        dates = list(frame.index)
        names = list(priced)
        mats = [frame[s].to_numpy(dtype=float) for s in priced]
        if CASH in weights:
            rf_on = rf_pct.reindex(sorted(set(rf_pct.index) | set(dates))).ffill().reindex(dates)
            gaps_days = np.diff([d.toordinal() for d in dates], prepend=dates[0].toordinal())
            growth = np.cumprod(1.0 + rf_on.to_numpy() / 100.0 * gaps_days / 365.0)
            mats.append(growth / growth[0])
            names.append(CASH)
        res = replay(dates, np.column_stack(mats), names, np.array([weights[s] for s in names]))
        window = f"{dates[0]:%Y-%m-%d} to {dates[-1]:%Y-%m-%d}"
        basis = _basis({s: series[s].basis for s in priced})
        meth = "historical buy-and-hold replay (FINANCIAL_MODELS §6.3)"
        v.available = True
        v.total_return = _metric(res.total_return, Unit.RATIO, meth, dates[-1], window, basis)
        v.max_drawdown = _metric(res.max_drawdown, Unit.RATIO, meth, dates[-1], window, basis)
        v.path = res.path
        v.contributions = res.contributions
        out.append(v)
    return HistoryView(episodes=out, assumptions=HISTORY_ASSUMPTIONS)


# ── Walk-forward backtest ─────────────────────────────────────────────


class BacktestIn(BaseModel):
    rebalance: Literal["monthly", "quarterly", "never"] = "quarterly"
    cost_bps: float = Field(default=5.0, ge=0, le=100)
    years: int | None = Field(
        default=None,
        ge=1,
        le=20,
        description=(
            "Years to evaluate (most recent). One more year before it is used only for "
            "estimation. None = all shared history."
        ),
    )


class StrategyOut(BaseModel):
    key: str
    title: str
    text: str
    total_return: Metric
    cagr: Metric
    volatility: Metric
    sharpe: Metric
    max_drawdown: Metric
    turnover: float
    costs: float
    curve: list[tuple[date, float]]


class BacktestView(BaseModel):
    available: bool
    unavailable_reason: str | None = None
    start: date | None = None
    end: date | None = None
    estimation_window: int | None = None
    rebalance: str
    cost_bps: float
    strategies: list[StrategyOut] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


BACKTEST_ASSUMPTIONS = [
    "Past results do not tell you what will happen next.",
    "Each strategy only uses prices known before each decision date (no look-ahead).",
    "Trading costs are included; taxes are not.",
    "Only the investments in this portfolio are used, from the date all of them have prices.",
]
STRATEGIES = {
    "yours": ("Your mix, kept on target", "Your current weights, restored at each rebalance."),
    "yours_hold": ("Your mix, left alone", "Your current weights, bought once and never adjusted."),
    "equal": ("Equal split", "The same share in each investment."),
    "min_var": ("Lowest risk", "Re-estimated each time for the least past swing."),
    "even_risk": ("Evenly spread risk", "Each investment adds about the same risk."),
    "hrp": ("Clustered risk", "Hierarchical risk parity (López de Prado, 2016)."),
}


def _downsample(dates: list[date], values: np.ndarray, n: int = 300) -> list[tuple[date, float]]:
    idx = np.unique(np.linspace(0, len(dates) - 1, min(n, len(dates))).astype(int))
    return [(dates[i], round(float(values[i]), 6)) for i in idx]


def _strategies(names: list[str], w: np.ndarray, periods: int, win: int) -> dict[str, bt.Strategy]:
    """The investor's mix, equal weight and the estimated strategies. Estimated strategies choose
    the risky part only; cash keeps the investor's own share, since with a riskless asset minimum
    variance would otherwise be all cash."""
    n = len(names)
    cash_i = [i for i, s in enumerate(names) if s == CASH]
    risky_i = [i for i in range(n) if i not in cash_i]
    cash_w = float(w[cash_i].sum()) if cash_i else 0.0

    def solve_with(fn: Any) -> Any:
        def solve(window: np.ndarray) -> np.ndarray:
            sub = window[:, risky_i]
            cov, _ = am.ledoit_wolf_covariance(sub, periods=periods)
            mu = sub.mean(axis=0) * periods
            sol = fn(mu, cov, op.FeasibleSet.long_only([names[i] for i in risky_i]))
            part = (
                sol.weights if sol.weights is not None else np.full(len(risky_i), 1 / len(risky_i))
            )
            out = np.zeros(n)
            out[risky_i] = np.asarray(part) * (1.0 - cash_w)
            if cash_i:
                out[cash_i] = cash_w / len(cash_i)
            return out

        return solve

    out: dict[str, bt.Strategy] = {"yours": bt.fixed(w), "equal": bt.equal(n)}
    if len(risky_i) >= 2:
        out["min_var"] = bt.estimated(win, solve_with(op.min_variance))
        out["even_risk"] = bt.estimated(win, solve_with(op.risk_parity))
        out["hrp"] = bt.estimated(win, solve_with(op.hrp))
    return out


def backtest(db: Session, holdings: list[dict[str, Any]], body: BacktestIn) -> BacktestView:
    weights = {h["symbol"]: float(h["weight"]) for h in holdings}
    view = BacktestView(
        available=False,
        rebalance=body.rebalance,
        cost_bps=body.cost_bps,
        assumptions=BACKTEST_ASSUMPTIONS,
    )
    if not weights:
        raise _bad("This portfolio has no holdings yet.")
    insts = _names(db, list(weights))
    data, missing, reason = load_returns(
        db, list(weights), insts, (body.years + 1) if body.years else 20
    )
    if data is None:
        view.unavailable_reason = reason or (
            "Quantara doesn't have price history yet for "
            + ", ".join(_label(insts, s) for s in missing)
            + "."
        )
        return view
    n_rows = data.r.shape[0]
    win = data.periods  # one year of estimation history
    if n_rows - win < data.periods // 2:
        view.unavailable_reason = (
            "A backtest needs about 18 months of shared price history for these investments; "
            f"there are {n_rows} days."
        )
        return view
    month = 21 if data.periods == am.TRADING_DAYS else 30
    every = {"monthly": month, "quarterly": 3 * month, "never": None}[body.rebalance]
    names = data.names
    w = np.array([weights[s] for s in names])
    strategies = _strategies(names, w, data.periods, win)
    dates = data.dates
    rf = data.rf
    start_d, end_d = dates[win], dates[-1]
    window = f"{start_d:%Y-%m-%d} to {end_d:%Y-%m-%d}"
    basis = _basis(data.bases)
    view.available = True
    view.start, view.end, view.estimation_window = start_d, end_d, win
    runs = [
        (k, bt.run(k, dates, data.r, s, start=win, every=every, cost_bps=body.cost_bps))
        for k, s in strategies.items()
    ]
    if every is not None:
        runs.insert(
            1,
            (
                "yours_hold",
                bt.run(
                    "yours_hold",
                    dates,
                    data.r,
                    bt.fixed(w),
                    start=win,
                    every=None,
                    cost_bps=body.cost_bps,
                ),
            ),
        )
    for key, res in runs:
        s = bt.summarise(res, data.periods, rf_daily=rf[win:])
        meth = f"walk-forward backtest, {body.rebalance} rebalancing, {body.cost_bps:g} bps costs"

        def m(v: float | None, unit: Unit = Unit.RATIO) -> Metric:
            return _metric(
                v,
                unit,
                meth,  # noqa: B023 - evaluated immediately
                end_d,
                window,
                basis,
                "Not defined for this result.",
                provider="quantara-backtest",
            )

        title, text = STRATEGIES[key]
        view.strategies.append(
            StrategyOut(
                key=key,
                title=title,
                text=text,
                total_return=m(s.total_return),
                cagr=m(s.cagr),
                volatility=m(s.volatility),
                sharpe=m(s.sharpe, Unit.UNITLESS),
                max_drawdown=m(s.max_drawdown),
                turnover=round(s.turnover, 4),
                costs=round(s.costs, 6),
                curve=_downsample(res.dates, res.values),
            )
        )
    return view
