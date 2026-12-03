"""Typed answer content: ordered text and visual blocks, built only from server evidence.

The model places a marker on its own line, ``[[viz TYPE E# option=value]]``. Quantara parses it,
checks that the type exists, that each evidence ID belongs to this user's conversation and is
still valid, that the evidence comes from a tool this view can draw, and that the options are
allowed; then it builds the block from the evidence payload. The model never supplies values,
units, dates or asset IDs. Invalid markers are removed and listed in the answer details
(docs/AI_COPILOT.md §8).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from quantara.copilot.evidence import Conversation, Evidence

Unit = Literal["pct", "pct_signed", "usd", "ratio", "number", "years", "months", "index"]
KIND_LABEL = {
    "market": "Market data",
    "historical": "Past results",
    "estimate": "Model estimate",
    "hypothetical": "Hypothetical",
    "policy": "Quantara policy",
    "proposal": "Pending proposal",
    "preference": "Your preference",
    "reference": "Quantara data",
}


class Provenance(BaseModel):
    kind: str
    label: str
    as_of: str | None = None
    window: str | None = None
    note: str | None = None


class _Visual(BaseModel):
    evidence: list[str]
    title: str
    provenance: Provenance


class TextBlock(BaseModel):
    type: Literal["text"] = "text"
    markdown: str


class MetricItem(BaseModel):
    label: str
    value: float | None
    unit: Unit
    note: str | None = None


class MetricsBlock(_Visual):
    type: Literal["metrics"] = "metrics"
    items: list[MetricItem]


class AllocationItem(BaseModel):
    symbol: str
    weight: float
    amount_usd: float | None = None


class AllocationBlock(_Visual):
    type: Literal["allocation"] = "allocation"
    items: list[AllocationItem]


class ExposureItem(BaseModel):
    label: str
    direct: float
    indirect: float = 0.0


class ExposureBlock(_Visual):
    type: Literal["exposure"] = "exposure"
    dimension: Literal["asset_class", "sector", "company"]
    items: list[ExposureItem]
    unknown_weight: float = 0.0
    unknown_funds: list[str] = Field(default_factory=list)
    limit: float | None = None


class BarItem(BaseModel):
    label: str
    value: float | None
    symbol: str | None = None
    note: str | None = None


class BarsBlock(_Visual):
    type: Literal["bars"] = "bars"
    unit: Unit
    items: list[BarItem]


class LineSeries(BaseModel):
    label: str
    points: list[tuple[str, float]]


class LineBlock(_Visual):
    type: Literal["line"] = "line"
    unit: Unit
    x: Literal["date", "year"] = "date"
    series: list[LineSeries]


class Column(BaseModel):
    key: str
    label: str
    unit: Unit | Literal["text"] = "text"


class TableBlock(_Visual):
    type: Literal["table"] = "table"
    columns: list[Column]
    rows: list[dict[str, str | float | None]]


class HeatmapBlock(_Visual):
    type: Literal["heatmap"] = "heatmap"
    labels: list[str]
    matrix: list[list[float | None]]


class Finding(BaseModel):
    severity: str
    title: str
    text: str
    advice: str
    rule_id: str


class RiskBlock(_Visual):
    type: Literal["risk"] = "risk"
    profile: str
    checks_run: int
    findings: list[Finding]
    notes: list[Finding] = Field(default_factory=list)


class MixRow(BaseModel):
    symbol: str
    before: float
    after: float


class MetricPair(BaseModel):
    label: str
    unit: Unit
    before: float | None
    after: float | None


class BeforeAfterBlock(_Visual):
    type: Literal["before_after"] = "before_after"
    before_label: str
    after_label: str
    rows: list[MixRow]
    metrics: list[MetricPair] = Field(default_factory=list)


class ScatterPoint(BaseModel):
    label: str
    x: float
    y: float
    highlight: bool = False


class ScatterBlock(_Visual):
    type: Literal["scatter", "frontier"] = "scatter"
    x_label: str
    y_label: str
    points: list[ScatterPoint]
    curve: list[tuple[float, float]] = Field(default_factory=list)


class ScenarioRow(BaseModel):
    symbol: str
    contribution: float | None
    change: float | None
    direct: bool


class ScenarioBlock(_Visual):
    type: Literal["scenario"] = "scenario"
    total: float | None
    low: float | None
    high: float | None
    direct: float | None
    knock_on: float | None
    rows: list[ScenarioRow]
    moves: dict[str, float]


class ScenarioControlBlock(_Visual):
    type: Literal["scenario_control"] = "scenario_control"
    portfolio_id: str
    symbol: str
    initial: float
    minimum: float = -0.6
    maximum: float = 0.6
    lookback: str = "3Y"
    total: float | None


class RuleBlock(_Visual):
    type: Literal["rule"] = "rule"
    heading: str
    body: str
    values: dict[str, float | str] = Field(default_factory=dict)


class ProposalBlock(_Visual):
    type: Literal["proposal"] = "proposal"
    proposal_id: str
    portfolio_id: str
    status: str
    rows: list[MixRow]


VisualBlock = Annotated[
    MetricsBlock
    | AllocationBlock
    | ExposureBlock
    | BarsBlock
    | LineBlock
    | TableBlock
    | HeatmapBlock
    | RiskBlock
    | BeforeAfterBlock
    | ScatterBlock
    | ScenarioBlock
    | ScenarioControlBlock
    | RuleBlock
    | ProposalBlock,
    Field(discriminator="type"),
]
ContentBlock = Annotated[
    TextBlock
    | MetricsBlock
    | AllocationBlock
    | ExposureBlock
    | BarsBlock
    | LineBlock
    | TableBlock
    | HeatmapBlock
    | RiskBlock
    | BeforeAfterBlock
    | ScatterBlock
    | ScenarioBlock
    | ScenarioControlBlock
    | RuleBlock
    | ProposalBlock,
    Field(discriminator="type"),
]


class BlockError(ValueError):
    pass


def _prov(ev: Evidence, window: str | None = None, note: str | None = None) -> Provenance:
    return Provenance(
        kind=ev.kind,
        label=KIND_LABEL.get(ev.kind, "Quantara data"),
        as_of=ev.as_of,
        window=window or ev.data.get("window") or ev.data.get("period_evaluated"),
        note=note,
    )


def _f(x: Any) -> float | None:
    return None if x is None else float(x)


# ── Renderers (evidence -> block) ──────────────────────────────────────


def _metrics(ev: Evidence, _o: dict[str, str]) -> MetricsBlock:
    d = ev.data
    items: list[MetricItem]
    if ev.tool == "portfolio_overview":
        items = [
            MetricItem(
                label="Return over the window", value=_f(d["return_over_window"]), unit="pct_signed"
            ),
            MetricItem(label="Volatility (yearly)", value=_f(d["volatility"]), unit="pct"),
            MetricItem(label="Largest fall", value=_f(d["largest_fall"]), unit="pct"),
            MetricItem(label="Sharpe ratio", value=_f(d["sharpe"]), unit="ratio"),
            MetricItem(
                label="Effective holdings",
                value=_f(d["effective_number_of_holdings"]),
                unit="number",
            ),
        ]
        title = f"{d['name']} over {d['lookback']}"
    elif ev.tool == "get_investment":
        items = [
            MetricItem(
                label="Last price", value=_f(d["last_price_usd"]), unit="usd", note=d.get("as_of")
            ),
            MetricItem(label="Latest session", value=_f(d["change_1d"]), unit="pct_signed"),
            MetricItem(label="Past year", value=_f(d["return_1y"]), unit="pct_signed"),
            MetricItem(label="Volatility (1 year)", value=_f(d["volatility_1y"]), unit="pct"),
            MetricItem(label="Largest fall (1 year)", value=_f(d["largest_fall_1y"]), unit="pct"),
        ]
        title = f"{d['name']} ({d['symbol']})"
    elif ev.tool == "run_backtest":
        s = next((x for x in d["strategies"] if x["key"] == "yours"), d["strategies"][0])
        items = [
            MetricItem(label="Total return", value=_f(s["total_return"]), unit="pct_signed"),
            MetricItem(label="Yearly return", value=_f(s["yearly_return"]), unit="pct_signed"),
            MetricItem(label="Volatility", value=_f(s["volatility"]), unit="pct"),
            MetricItem(label="Largest fall", value=_f(s["largest_fall"]), unit="pct"),
        ]
        title = s["title"]
    elif ev.tool == "build_portfolio":
        items = [
            MetricItem(
                label="Estimated yearly return",
                value=_f(d["expected_yearly_return_estimate"]),
                unit="pct",
            ),
            MetricItem(
                label="Estimated volatility", value=_f(d["volatility_estimate"]), unit="pct"
            ),
            MetricItem(label="Holdings", value=float(len(d["weights"])), unit="number"),
        ]
        title = f"Draft {d['goal']} portfolio ({d['risk_level']})"
    elif ev.tool == "finance_calculator":
        unit_for = {"months": "months", "years_rule_of_72": "years", "years_exact": "years"}
        items = [
            MetricItem(
                label=k.replace("_", " ").capitalize(), value=_f(v), unit=unit_for.get(k, "usd")
            )
            for k, v in d["results"].items()
        ]
        title = d["calculation"].replace("_", " ").capitalize()
    else:
        raise BlockError("no metrics view")
    return MetricsBlock(evidence=[ev.id], title=title, provenance=_prov(ev), items=items)


def _allocation(ev: Evidence, o: dict[str, str]) -> AllocationBlock:
    d = ev.data
    amounts: dict[str, float] = {}
    if ev.tool == "portfolio_overview":
        w = {h["symbol"]: h["weight"] for h in d["holdings"]}
        title = d["name"]
    elif ev.tool == "build_portfolio":
        w, title, amounts = d["weights"], "Draft allocation", d.get("amounts_usd") or {}
    elif ev.tool == "suggest_improvements":
        key = o.get("alt", "fit")
        alt = next((x for x in d["alternatives"] if x["key"] == key), None)
        if alt is None or alt["status"] != "OPTIMAL":
            raise BlockError(f"alternative {key} unavailable")
        w, title = alt["weights"], alt["title"]
    elif ev.tool == "compare_versions":
        side = "version_a" if o.get("side", "b") == "a" else "version_b"
        w, title = d[side]["weights"], f"Version {d[side]['version']}"
    elif ev.tool in ("propose_change", "propose_new_portfolio"):
        w, title = d["weights"], "Proposed allocation"
    else:
        raise BlockError("no allocation view")
    items = [
        AllocationItem(symbol=s, weight=float(x), amount_usd=_f(amounts.get(s)))
        for s, x in sorted(w.items(), key=lambda kv: -kv[1])
    ]
    return AllocationBlock(evidence=[ev.id], title=title, provenance=_prov(ev), items=items)


def _exposure(ev: Evidence, o: dict[str, str]) -> ExposureBlock:
    d = ev.data
    dim = o.get("dim", "sector")
    if dim not in ("asset_class", "sector", "company"):
        raise BlockError("dim must be asset_class, sector or company")
    unknown = [u["symbol"] for u in d["unknown_contents"]]
    limit = None
    if dim == "asset_class":
        items = [
            ExposureItem(label=k.replace("_", " ").capitalize(), direct=float(v))
            for k, v in d["by_asset_class"].items()
        ]
        title = "By asset class"
    elif dim == "sector":
        items = [
            ExposureItem(
                label=s["sector"], direct=float(s["direct"]), indirect=float(s["through_funds"])
            )
            for s in d["sectors"]
        ]
        title, limit = "By sector (incl. S&P 500 fund contents)", _f(d["limits"].get("sector_max"))
    else:
        items = [
            ExposureItem(
                label=f"{c['name']} ({c['symbol']})",
                direct=float(c["direct"]),
                indirect=float(c["through_funds"]),
            )
            for c in d["companies"][:10]
        ]
        title, limit = "Largest company exposures", _f(d["limits"].get("single_stock_max"))
    return ExposureBlock(
        evidence=[ev.id],
        title=title,
        provenance=_prov(ev, note="Quantara policy limit shown as a line" if limit else None),
        dimension=dim,
        items=items,
        unknown_weight=float(d["unknown_weight"] or 0.0) if dim != "asset_class" else 0.0,
        unknown_funds=unknown if dim != "asset_class" else [],
        limit=limit,
    )


COMPARE_METRICS: dict[str, tuple[str, Unit]] = {
    "return_1y": ("Past-year return", "pct_signed"),
    "volatility_1y": ("Volatility (1 year)", "pct"),
    "largest_fall_1y": ("Largest fall (1 year)", "pct"),
    "return_period": ("Return over the period", "pct_signed"),
    "volatility_period": ("Volatility over the period", "pct"),
    "largest_fall_period": ("Largest fall over the period", "pct"),
}


def _bars(ev: Evidence, o: dict[str, str]) -> BarsBlock:
    d = ev.data
    if ev.tool == "compare_investments":
        m = o.get("metric", "return_period" if d.get("window") else "return_1y")
        if m not in COMPARE_METRICS:
            raise BlockError("unknown metric")
        label, unit = COMPARE_METRICS[m]
        items = [
            BarItem(label=i["name"], symbol=i["symbol"], value=_f(i.get(m)))
            for i in d["investments"]
        ]
        title = label + (f" ({d['period']})" if m.endswith("period") else "")
    elif ev.tool == "market_movers":
        unit = "pct_signed"
        items = [
            BarItem(
                label=i["name"], symbol=i["symbol"], value=_f(i[d["metric"]]), note=i.get("as_of")
            )
            for i in d["items"]
        ]
        title = ("Latest session" if d["metric"] == "change_1d" else "Past year") + (
            " by sector" if d["scope"] == "sectors" else ""
        )
    elif ev.tool == "past_crises":
        unit = "pct_signed"
        items = [
            BarItem(
                label=e["title"],
                value=_f(e["total_return"]),
                note=None if e["available"] else e["reason"],
            )
            for e in d["episodes"]
        ]
        title = "Your current mix in past crises"
    else:
        raise BlockError("no bars view")
    return BarsBlock(evidence=[ev.id], title=title, provenance=_prov(ev), unit=unit, items=items)


def _line(ev: Evidence, o: dict[str, str]) -> LineBlock:
    p = ev.payload
    if ev.tool in ("compare_investments", "get_investment"):
        series = [
            LineSeries(label=s, points=[(a, float(b)) for a, b in pts])
            for s, pts in p.get("series", {}).items()
        ]
        title, unit = "Growth of 1 (price only)", "index"
    elif ev.tool == "run_backtest":
        keys = o.get("strategies", "yours,equal,min_var").split(",")
        names = {s["key"]: s["title"] for s in ev.data["strategies"]}
        series = [
            LineSeries(label=names.get(k, k), points=[(a, float(b)) for a, b in p["curves"][k]])
            for k in keys
            if k in p.get("curves", {})
        ]
        title, unit = "Growth of 1 on past prices", "index"
    elif ev.tool == "portfolio_overview":
        series = [
            LineSeries(
                label=ev.data["name"], points=[(a, float(b)) for a, b in p.get("growth", [])]
            )
        ]
        title, unit = "Value over the window", "index"
    elif ev.tool == "finance_calculator":
        series = [
            LineSeries(
                label=p.get("path_label") or "Value",
                points=[(str(a), float(b)) for a, b in p.get("path", [])],
            )
        ]
        return LineBlock(
            evidence=[ev.id],
            title=p.get("path_label") or "Projection",
            provenance=_prov(ev),
            unit="usd",
            x="year",
            series=series,
        )
    else:
        raise BlockError("no line view")
    if not series or not any(s.points for s in series):
        raise BlockError("no history in this evidence")
    return LineBlock(evidence=[ev.id], title=title, provenance=_prov(ev), unit=unit, series=series)


def _table(ev: Evidence, _o: dict[str, str]) -> TableBlock:
    d = ev.data
    if ev.tool == "compare_investments":
        period = bool(d.get("window"))
        cols = [Column(key="name", label="Investment")]
        keys = (
            ["return_period", "volatility_period", "largest_fall_period"]
            if period
            else ["return_1y", "volatility_1y", "largest_fall_1y"]
        )
        cols += [
            Column(key=k, label=COMPARE_METRICS[k][0], unit=COMPARE_METRICS[k][1]) for k in keys
        ]
        rows = [
            {"name": f"{i['name']} ({i['symbol']})", **{k: _f(i.get(k)) for k in keys}}
            for i in d["investments"]
        ]
        title = f"Side by side ({d['period']})" if period else "Side by side"
    elif ev.tool == "suggest_improvements":
        cols = [
            Column(key="title", label="Option"),
            Column(key="ret", label="Est. yearly return", unit="pct"),
            Column(key="vol", label="Est. volatility", unit="pct"),
            Column(key="moved", label="Share moved", unit="pct"),
        ]
        rows = [
            {
                "title": x["title"] + (" (suggested)" if x["recommended"] else ""),
                "ret": _f(x["expected_yearly_return_estimate"]),
                "vol": _f(x["volatility_estimate"]),
                "moved": _f(x["share_moved"]),
            }
            for x in d["alternatives"]
            if x["status"] == "OPTIMAL"
        ]
        title = "Options compared (estimates)"
    elif ev.tool in ("compare_allocations", "compare_versions"):
        a_key, b_key = (
            ("current", "alternative")
            if ev.tool == "compare_allocations"
            else ("version_a", "version_b")
        )
        a_lab = (
            "Current"
            if ev.tool == "compare_allocations"
            else f"Version {d['version_a']['version']}"
        )
        b_lab = (
            d["alternative"]["title"]
            if ev.tool == "compare_allocations"
            else f"Version {d['version_b']['version']}"
        )
        cols = [
            Column(key="m", label="Measure"),
            Column(key="a", label=a_lab),
            Column(key="b", label=b_lab),
        ]
        rows = []
        for k, lab in (
            ("yearly_return", "Yearly return"),
            ("volatility", "Volatility"),
            ("largest_fall", "Largest fall"),
        ):
            rows.append({"m": lab, "a": _f(d[a_key][k]), "b": _f(d[b_key][k])})
        cols[1].unit = cols[2].unit = "pct"
        title = "Same past prices, two mixes"
    elif ev.tool == "market_movers":
        cols = [
            Column(key="name", label="Investment"),
            Column(key="v", label="Change", unit="pct_signed"),
            Column(key="as_of", label="As of"),
        ]
        rows = [
            {"name": f"{i['name']} ({i['symbol']})", "v": _f(i[d["metric"]]), "as_of": i["as_of"]}
            for i in d["items"]
        ]
        title = "Ranked"
    elif ev.tool == "run_backtest":
        bt: tuple[tuple[str, str, Unit], ...] = (
            ("total_return", "Total return", "pct_signed"),
            ("yearly_return", "Yearly return", "pct_signed"),
            ("volatility", "Volatility", "pct"),
            ("largest_fall", "Largest fall", "pct_signed"),
            ("sharpe", "Sharpe ratio", "ratio"),
        )
        cols = [Column(key="title", label="Strategy")]
        cols += [Column(key=k, label=lab, unit=u) for k, lab, u in bt]
        rows = [
            {"title": s["title"], **{k: _f(s.get(k)) for k, _, _ in bt}} for s in d["strategies"]
        ]
        title = "Strategies on the same past prices"
    else:
        raise BlockError("no table view")
    return TableBlock(evidence=[ev.id], title=title, provenance=_prov(ev), columns=cols, rows=rows)


def _heatmap(ev: Evidence, _o: dict[str, str]) -> HeatmapBlock:
    corr = ev.payload.get("correlation") or ev.data.get("correlation")
    if not corr:
        raise BlockError("no correlations in this evidence")
    return HeatmapBlock(
        evidence=[ev.id],
        title="How they moved together (correlation of daily returns)",
        provenance=_prov(ev),
        labels=list(corr["symbols"]),
        matrix=[[_f(x) for x in row] for row in corr["matrix"]],
    )


def _risk(ev: Evidence, _o: dict[str, str]) -> RiskBlock:
    d = ev.data

    def f(x: dict[str, Any]) -> Finding:
        return Finding(
            severity=x["severity"],
            title=x["title"],
            text=x["explanation"],
            advice=x["advice"],
            rule_id=x["rule_id"],
        )

    return RiskBlock(
        evidence=[ev.id],
        title="Risk checks",
        provenance=_prov(ev, note="Limits are Quantara policy assumptions"),
        profile=d["profile"],
        checks_run=d["checks_run"],
        findings=[f(x) for x in d["findings"]],
        notes=[f(x) for x in d["data_notes"]],
    )


def _before_after(ev: Evidence, o: dict[str, str]) -> BeforeAfterBlock:
    d = ev.data
    metrics: list[MetricPair] = []
    if ev.tool == "suggest_improvements":
        key = o.get("alt", "fit")
        cur = next(x for x in d["alternatives"] if x["key"] == "current")
        alt = next((x for x in d["alternatives"] if x["key"] == key), None)
        if alt is None or alt["status"] != "OPTIMAL":
            raise BlockError(f"alternative {key} unavailable")
        before, after, b_lab, a_lab = cur["weights"], alt["weights"], "Now", alt["title"]
        metrics = [
            MetricPair(
                label="Est. yearly return",
                unit="pct",
                before=_f(cur["expected_yearly_return_estimate"]),
                after=_f(alt["expected_yearly_return_estimate"]),
            ),
            MetricPair(
                label="Est. volatility",
                unit="pct",
                before=_f(cur["volatility_estimate"]),
                after=_f(alt["volatility_estimate"]),
            ),
        ]
    elif ev.tool == "compare_allocations":
        before, after = d["current"]["weights"], d["alternative"]["weights"]
        b_lab, a_lab = "Now", d["alternative"]["title"]
        metrics = [
            MetricPair(
                label=lab, unit="pct", before=_f(d["current"][k]), after=_f(d["alternative"][k])
            )
            for k, lab in (
                ("yearly_return", "Past yearly return"),
                ("volatility", "Past volatility"),
                ("largest_fall", "Largest fall"),
            )
        ]
    elif ev.tool == "compare_versions":
        before, after = d["version_a"]["weights"], d["version_b"]["weights"]
        b_lab, a_lab = (
            f"Version {d['version_a']['version']}",
            f"Version {d['version_b']['version']}",
        )
    elif ev.tool in ("propose_change", "propose_new_portfolio"):
        before, after, b_lab, a_lab = (
            ev.payload.get("current_weights", {}),
            d["weights"],
            "Now",
            "Proposed",
        )
    else:
        raise BlockError("no before/after view")
    syms = sorted(
        set(before) | set(after), key=lambda s: -max(before.get(s, 0.0), after.get(s, 0.0))
    )
    rows = [
        MixRow(symbol=s, before=float(before.get(s, 0.0)), after=float(after.get(s, 0.0)))
        for s in syms
    ]
    return BeforeAfterBlock(
        evidence=[ev.id],
        title=f"{b_lab} vs {a_lab}",
        provenance=_prov(ev),
        before_label=b_lab,
        after_label=a_lab,
        rows=rows,
        metrics=metrics,
    )


def _scatter(ev: Evidence, _o: dict[str, str], *, frontier: bool = False) -> ScatterBlock:
    d = ev.data
    curve: list[tuple[float, float]] = []
    if ev.tool == "compare_investments" and not frontier:
        period = bool(d.get("window"))
        rk, vk = (
            ("return_period", "volatility_period") if period else ("return_1y", "volatility_1y")
        )
        pts = [
            ScatterPoint(label=i["symbol"], x=float(i[vk]), y=float(i[rk]))
            for i in d["investments"]
            if i.get(vk) is not None and i.get(rk) is not None
        ]
        x_lab, y_lab = "Volatility", "Return" + (f" ({d['period']})" if period else " (1 year)")
    elif ev.tool == "suggest_improvements":
        pts = [
            ScatterPoint(
                label=x["title"],
                x=float(x["volatility_estimate"]),
                y=float(x["expected_yearly_return_estimate"]),
                highlight=x["recommended"] or x["key"] == "current",
            )
            for x in d["alternatives"]
            if x["status"] == "OPTIMAL"
            and x["volatility_estimate"] is not None
            and x["expected_yearly_return_estimate"] is not None
        ]
        curve = [(float(a), float(b)) for a, b in ev.payload.get("frontier", [])]
        x_lab, y_lab = "Estimated volatility", "Estimated yearly return"
        if frontier and not curve:
            raise BlockError("no frontier in this evidence")
    else:
        raise BlockError("no scatter view")
    return ScatterBlock(
        type="frontier" if frontier else "scatter",
        evidence=[ev.id],
        title="Efficient frontier (estimates)" if frontier else "Risk and return",
        provenance=_prov(ev),
        x_label=x_lab,
        y_label=y_lab,
        points=pts,
        curve=curve,
    )


def _scenario(ev: Evidence, _o: dict[str, str]) -> ScenarioBlock:
    d = ev.data
    if not d.get("available"):
        raise BlockError("scenario unavailable")
    rows = [
        ScenarioRow(
            symbol=h["symbol"],
            contribution=_f(h["contribution"]),
            change=_f(h["change_estimate"]),
            direct=h["directly_shocked"],
        )
        for h in d["holdings"]
    ]
    return ScenarioBlock(
        evidence=[ev.id],
        title=d["scenario"],
        provenance=_prov(ev, note="Not a prediction; real crises can be worse"),
        total=_f(d["portfolio_change_estimate"]),
        low=_f(d["range_low"]),
        high=_f(d["range_high"]),
        direct=_f(d["direct_impact"]),
        knock_on=_f(d["modelled_knock_on_impact"]),
        rows=rows,
        moves={k: float(v) for k, v in d["assumed_moves"].items()},
    )


def _scenario_control(ev: Evidence, _o: dict[str, str]) -> ScenarioControlBlock:
    d, p = ev.data, ev.payload
    if not d.get("available") or len(d.get("assumed_moves", {})) != 1:
        raise BlockError("the slider needs a what-if on exactly one investment")
    sym, move = next(iter(d["assumed_moves"].items()))
    return ScenarioControlBlock(
        evidence=[ev.id],
        title=f"Adjust the move in {sym}",
        provenance=_prov(ev, note="Each change re-runs Quantara's scenario model"),
        portfolio_id=str(p["portfolio_id"]),
        symbol=sym,
        initial=float(move),
        lookback=str(p.get("lookback", "3Y")),
        total=_f(d["portfolio_change_estimate"]),
    )


def _rule(ev: Evidence, _o: dict[str, str]) -> RuleBlock:
    d = ev.data
    if "rule_id" in d:
        values: dict[str, float | str] = {**d["limits_for_profile"], **d["general_settings"]}
        return RuleBlock(
            evidence=[ev.id],
            title=d["rule_id"],
            provenance=_prov(ev, note="Quantara policy assumption, not an industry standard"),
            heading=d["title"],
            body=d["rationale"] or d["description"],
            values=values,
        )
    if "limit" in d:
        return RuleBlock(
            evidence=[ev.id],
            title=d["limit"],
            provenance=_prov(ev, note="Quantara policy assumption, not an industry standard"),
            heading=f"Limit for a {d['profile']} profile",
            body=d["note"],
            values={k: v for k, v in d["all_profiles"].items() if v is not None},
        )
    if "topic" in d:
        return RuleBlock(
            evidence=[ev.id],
            title=d["topic"],
            provenance=_prov(ev),
            heading="How Quantara does it",
            body=d["explanation"],
        )
    raise BlockError("no rule view")


def _proposal(ev: Evidence, _o: dict[str, str]) -> ProposalBlock:
    p = ev.payload
    before, after = p.get("current_weights", {}), ev.data["weights"]
    syms = sorted(set(before) | set(after), key=lambda s: -after.get(s, 0.0))
    return ProposalBlock(
        evidence=[ev.id],
        title=ev.data.get("alternative") or ev.data.get("name") or "Proposal",
        provenance=_prov(ev, note="Nothing changes until you approve it"),
        proposal_id=str(p["proposal_id"]),
        portfolio_id=str(p["portfolio_id"]),
        status=str(p.get("status", "pending")),
        rows=[
            MixRow(symbol=s, before=float(before.get(s, 0.0)), after=float(after.get(s, 0.0)))
            for s in syms
        ],
    )


Renderer = Callable[[Evidence, dict[str, str]], Any]
VIEWS: dict[str, tuple[frozenset[str], Renderer, frozenset[str]]] = {
    "metrics": (
        frozenset(
            {
                "portfolio_overview",
                "get_investment",
                "run_backtest",
                "build_portfolio",
                "finance_calculator",
            }
        ),
        _metrics,
        frozenset(),
    ),
    "allocation": (
        frozenset(
            {
                "portfolio_overview",
                "build_portfolio",
                "suggest_improvements",
                "compare_versions",
                "propose_change",
                "propose_new_portfolio",
            }
        ),
        _allocation,
        frozenset({"alt", "side"}),
    ),
    "exposure": (frozenset({"get_exposures"}), _exposure, frozenset({"dim"})),
    "bars": (
        frozenset({"compare_investments", "market_movers", "past_crises"}),
        _bars,
        frozenset({"metric"}),
    ),
    "line": (
        frozenset(
            {
                "compare_investments",
                "get_investment",
                "run_backtest",
                "portfolio_overview",
                "finance_calculator",
            }
        ),
        _line,
        frozenset({"strategies"}),
    ),
    "table": (
        frozenset(
            {
                "compare_investments",
                "suggest_improvements",
                "compare_allocations",
                "compare_versions",
                "market_movers",
                "run_backtest",
            }
        ),
        _table,
        frozenset(),
    ),
    "heatmap": (frozenset({"portfolio_overview", "compare_investments"}), _heatmap, frozenset()),
    "risk": (frozenset({"check_risk"}), _risk, frozenset()),
    "before_after": (
        frozenset(
            {
                "suggest_improvements",
                "compare_allocations",
                "compare_versions",
                "propose_change",
                "propose_new_portfolio",
            }
        ),
        _before_after,
        frozenset({"alt"}),
    ),
    "scatter": (frozenset({"compare_investments", "suggest_improvements"}), _scatter, frozenset()),
    "frontier": (
        frozenset({"suggest_improvements"}),
        lambda e, o: _scatter(e, o, frontier=True),
        frozenset(),
    ),
    "scenario": (frozenset({"run_scenario"}), _scenario, frozenset()),
    "scenario_control": (frozenset({"run_scenario"}), _scenario_control, frozenset()),
    "rule": (frozenset({"explain_rule"}), _rule, frozenset()),
    "proposal": (frozenset({"propose_change", "propose_new_portfolio"}), _proposal, frozenset()),
}
# Default view per tool, used by guided mode (no LLM) and for proposals the model did not show.
DEFAULT_VIEW = {
    "portfolio_overview": "metrics",
    "get_investment": "metrics",
    "compare_investments": "table",
    "market_movers": "bars",
    "get_exposures": "exposure",
    "check_risk": "risk",
    "suggest_improvements": "before_after",
    "compare_allocations": "before_after",
    "compare_versions": "before_after",
    "run_scenario": "scenario",
    "past_crises": "bars",
    "run_backtest": "line",
    "build_portfolio": "allocation",
    "propose_change": "proposal",
    "propose_new_portfolio": "proposal",
    "explain_rule": "rule",
    "finance_calculator": "metrics",
}

MARKER = re.compile(
    r"^[ \t]*\[\[viz\s+([a-z_]+)((?:\s+E\d+)+)((?:\s+[a-z_]+=[A-Za-z0-9_,./-]+)*)\s*\]\][ \t]*$",
    re.MULTILINE,
)
ANY_MARKER = re.compile(r"\[\[(?:viz|followups)[^\]]*\]\]")
# Follow-ups belong on their own line, but the model sometimes appends them to the last sentence.
FOLLOWUPS = re.compile(r"[ \t]*\[\[followups:\s*(.+?)\]\][ \t]*$", re.MULTILINE)
# Evidence IDs are internal: "(E3)" or "[E1, E2]" in prose is removed (Details lists the evidence).
EVIDENCE_REF = re.compile(r"[ \t]*[(\[]E\d+(?:\s*(?:,|;|/|&|and)\s*E\d+)*[)\]]")
FENCE = re.compile(r"```.*?```", re.DOTALL)


def render(view: str, ev_ids: list[str], opts: dict[str, str], conv: Conversation) -> Any:
    spec = VIEWS.get(view)
    if spec is None:
        raise BlockError(f"unknown view '{view}'")
    tools, fn, allowed = spec
    bad = set(opts) - allowed
    if bad:
        raise BlockError(f"option(s) not allowed for {view}: {', '.join(sorted(bad))}")
    if len(ev_ids) != 1:
        raise BlockError("one evidence ID per visual")
    ev = conv.get(ev_ids[0])
    if ev is None:
        raise BlockError(f"{ev_ids[0]} is not evidence in this conversation")
    if not ev.valid:
        raise BlockError(f"{ev.id} is no longer valid ({ev.invalid_reason})")
    if ev.tool not in tools:
        raise BlockError(f"{view} cannot be drawn from {ev.tool}")
    try:
        return fn(ev, opts)
    except (KeyError, TypeError, StopIteration) as e:
        raise BlockError(f"{view} could not be built from {ev.id}") from e


def _strip_markers(md: str, dropped: list[str]) -> str:
    """Remove stray markers outside code fences (inside a fence the text is shown as written)."""
    fences = [(m.start(), m.end()) for m in FENCE.finditer(md)]

    def keep(m: re.Match[str]) -> str:
        if any(a <= m.start() < b for a, b in fences):
            return m.group(0)
        dropped.append(f"malformed marker {m.group(0)[:60]}")
        return ""

    return re.sub(r"\n{3,}", "\n\n", ANY_MARKER.sub(keep, md)).strip()


def compose(text: str, conv: Conversation) -> tuple[list[Any], list[str], list[str], list[str]]:
    """Split the model's answer into ordered blocks.

    Returns (content blocks, follow-ups, dropped-marker reasons, evidence ids shown)."""
    fences = [(m.start(), m.end()) for m in FENCE.finditer(text)]

    def in_fence(pos: int) -> bool:
        return any(a <= pos < b for a, b in fences)

    followups: list[str] = []
    for m in FOLLOWUPS.finditer(text):
        if not in_fence(m.start()):
            followups += [q.strip()[:160] for q in m.group(1).split("|") if q.strip()]
    text = FOLLOWUPS.sub(lambda m: "" if not in_fence(m.start()) else m.group(0), text)
    fences = [(m.start(), m.end()) for m in FENCE.finditer(text)]
    text = EVIDENCE_REF.sub(lambda m: "" if not in_fence(m.start()) else m.group(0), text)
    fences = [(m.start(), m.end()) for m in FENCE.finditer(text)]

    blocks: list[Any] = []
    dropped: list[str] = []
    shown: list[str] = []
    pos = 0
    for m in MARKER.finditer(text):
        if in_fence(m.start()):
            continue
        chunk = text[pos : m.start()].strip()
        if chunk:
            blocks.append(TextBlock(markdown=chunk))
        pos = m.end()
        view = m.group(1)
        ids = m.group(2).split()
        opts = dict(kv.split("=", 1) for kv in m.group(3).split())
        try:
            blocks.append(render(view, ids, opts, conv))
            shown += ids
        except BlockError as e:
            dropped.append(f"{view} {' '.join(ids)}: {e}")
    tail = text[pos:].strip()
    # Malformed markers anywhere else are removed, never shown as raw text.
    if tail:
        blocks.append(TextBlock(markdown=tail))
    for b in blocks:
        if isinstance(b, TextBlock) and ANY_MARKER.search(b.markdown):
            b.markdown = _strip_markers(b.markdown, dropped)
    blocks = [b for b in blocks if not (isinstance(b, TextBlock) and not b.markdown)]
    return blocks, followups[:2], dropped, shown


def default_block(ev: Evidence, conv: Conversation) -> Any | None:
    view = DEFAULT_VIEW.get(ev.tool)
    if view is None:
        return None
    try:
        return render(view, [ev.id], {}, conv)
    except BlockError:
        return None
