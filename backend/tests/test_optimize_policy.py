"""Optimiser 2.0 policy: asset-class priors, commodity cap, growth floor, cash cap, look-through,
the new risk rules, and the backtest period. Price rows are the synthetic fixtures from
test_advisor.py; they exercise the policy, not markets.
"""

from __future__ import annotations

import uuid
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.knowledge.policy import load_policy
from quantara.portfolio.lookthrough import sp500_holdings
from quantara.portfolio.optimize import OptimizeIn, optimize, returns_with_gaps
from tests.helpers import login, make_user
from tests.test_advisor import _portfolio

pytestmark = pytest.mark.db
NIL = uuid.UUID(int=0)
GROWTH = {"equity", "real_estate", "crypto"}
CLASS = {
    "AAPL": "equity",
    "NVDA": "equity",
    "SPY": "equity",
    "VTI": "equity",
    "QQQ": "equity",
    "VEA": "equity",
    "VWO": "equity",
    "VNQ": "real_estate",
    "AGG": "bond",
    "IEF": "bond",
    "SGOV": "bond",
    "GLD": "commodity",
    "BTC/USD": "crypto",
    "ETH/USD": "crypto",
    "CASH": "cash",
}


def _run(
    db: Session,
    uid: uuid.UUID,
    holdings: dict[str, float],
    profile: str,
    add: list[str] | None = None,
) -> Any:
    return optimize(
        db,
        user_id=uid,
        portfolio_id=NIL,
        version=0,
        holdings=[{"symbol": s, "weight": w} for s, w in holdings.items()],
        body=OptimizeIn(goal="fit", lookback="1Y", add=add or []),
        profile=profile,
    )


def _w(alt: Any) -> dict[str, float]:
    return {x.symbol: x.weight for x in alt.weights if x.weight > 1e-9}


def test_growth_case_meets_every_policy_limit(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    uid = make_user(market, "opt@example.test", "investor")
    prof = load_policy("risk_limits").data["profiles"]["growth"]
    aapl_in_index = sp500_holdings().members["AAPL"].weight
    with market() as db:
        v = _run(
            db,
            uid,
            {"AAPL": 0.55, "VEA": 0.15, "QQQ": 0.15, "AGG": 0.10, "GLD": 0.05},
            "growth",
            ["SPY", "CASH"],
        )
    assert v.available
    ids = {c.id for c in v.constraints}
    assert "company:AAPL" in ids  # AAPL is limited including what SPY holds
    assert "growth_min" in ids
    assert "group_max:commodity" in ids
    for alt in v.alternatives:
        if alt.key == "current" or alt.status != "OPTIMAL":
            continue
        w = _w(alt)
        assert sum(w.values()) == pytest.approx(1.0, abs=1e-6)
        assert w.get("GLD", 0) <= prof["commodity_max"] + 1e-4, alt.key
        assert w.get("CASH", 0) <= prof["cash_max"] + 1e-4, alt.key
        through = w.get("AAPL", 0) + w.get("SPY", 0) * aapl_in_index
        assert through <= prof["single_stock_max"] + 1e-4, (alt.key, through)
        growth = sum(x for s, x in w.items() if CLASS.get(s) in GROWTH)
        if alt.key in ("fit", "efficient"):
            assert growth >= prof["growth_min"] - 1e-4, (alt.key, growth)
    assert any("lowest-risk option does not apply" in n for n in v.notes), v.notes
    # Asset-class priors, not one shared Sharpe ratio.
    est = v.estimates
    assert est is not None
    assert est.mean_method == "class_prior_bayes"
    methods = {p.symbol: p.method for p in est.priors}
    assert methods["AGG"] == "yield"
    assert methods["GLD"] == "commodity"
    assert methods["AAPL"] == "capm"
    for p in est.priors:
        lo, hi = sorted((p.prior, p.historical))
        assert lo - 1e-9 <= p.posterior <= hi + 1e-9
        assert 0 <= p.history_weight <= 1
    assert "DGS3MO" in est.risk_free_source
    assert {s.key for s in est.sensitivity} >= {"blend", "prior", "history"}


def test_cash_never_exceeds_its_cap_broad_funds_are_considered_instead(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    """1.5.0: cash is not raised past cash_max to absorb what the crypto limit leaves over; the
    policy's diversifier funds are considered, and the suggestion says so."""
    uid = make_user(market, "cash@example.test", "investor")
    prof = load_policy("risk_limits").data["profiles"]["balanced"]
    with market() as db:
        v = _run(db, uid, {"BTC/USD": 0.5, "CASH": 0.5}, "balanced")
    fit = next(a for a in v.alternatives if a.key == "fit")
    assert fit.status == "OPTIMAL"
    assert v.recommended == "fit"
    assert any("broad funds were considered" in n for n in v.notes), v.notes
    assert not any("has to stay in cash" in n for n in v.notes)
    diversifiers = set(load_policy("risk_limits").data["diversifiers"])
    for alt in v.alternatives:
        if alt.key == "current" or alt.status != "OPTIMAL":
            continue
        w = _w(alt)
        assert sum(w.values()) == pytest.approx(1.0, abs=1e-6)
        assert w.get("BTC/USD", 0) <= prof["crypto_max"] + 1e-4, alt.key
        assert prof["cash_min"] - 1e-4 <= w.get("CASH", 0) <= prof["cash_max"] + 1e-4, alt.key
        assert set(w) <= {"BTC/USD", "CASH", *diversifiers}, alt.key


@pytest.mark.parametrize("profile", ["conservative", "balanced", "aggressive"])
def test_cash_is_never_added_when_not_held(
    client: TestClient, market: sessionmaker[Session], profile: str
) -> None:
    uid = make_user(market, f"nocash-{profile}@example.test", "investor")
    with market() as db:
        v = _run(
            db, uid, {"AAPL": 0.55, "VEA": 0.15, "QQQ": 0.15, "AGG": 0.10, "GLD": 0.05}, profile
        )
    assert v.available
    assert "group_min:cash" not in {c.id for c in v.constraints}
    for alt in v.alternatives:
        assert "CASH" not in _w(alt), (profile, alt.key)


def test_single_stock_portfolio_is_diversified_without_cash(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    uid = make_user(market, "single@example.test", "investor")
    prof = load_policy("risk_limits").data["profiles"]["balanced"]
    with market() as db:
        v = _run(db, uid, {"NVDA": 1.0}, "balanced")
    assert v.recommended == "fit", (v.notes, v.conflict)
    assert any("broad funds were considered" in n for n in v.notes)
    for alt in v.alternatives:
        if alt.key == "current" or alt.status != "OPTIMAL":
            continue
        w = _w(alt)
        assert "CASH" not in w, alt.key
        assert w.get("NVDA", 0) <= prof["single_stock_max"] + 1e-4, alt.key


def test_excluding_held_cash_drops_its_minimum(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    uid = make_user(market, "excash@example.test", "investor")
    with market() as db:
        v = optimize(
            db,
            user_id=uid,
            portfolio_id=NIL,
            version=0,
            holdings=[
                {"symbol": s, "weight": w} for s, w in {"VTI": 0.6, "AGG": 0.3, "CASH": 0.1}.items()
            ],
            body=OptimizeIn(goal="fit", lookback="1Y", exclude=["CASH"]),
            profile="balanced",
        )
    assert v.conflict is None
    assert v.recommended == "fit"
    for alt in v.alternatives:
        if alt.key != "current":
            assert "CASH" not in _w(alt), alt.key


def _insights(client: TestClient, h: dict[str, str], holdings: list[dict[str, Any]]) -> set[str]:
    pid = _portfolio(client, h, holdings, "Rules")
    r = client.get(f"/api/v1/portfolios/{pid}/risk", headers=h)
    assert r.status_code == 200, r.text
    d = r.json()["diagnosis"]
    return {i["rule_id"] for i in d["insights"] + d["data_notes"]}  # data quality goes to notes


def test_new_risk_rules_fire_on_their_conditions(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    make_user(market, "rules@example.test", "investor")
    h = login(client, "rules@example.test")
    mixed = _insights(
        client,
        h,
        [
            {"symbol": "SPY", "weight": 0.45},
            {"symbol": "AAPL", "weight": 0.08},
            {"symbol": "QQQ", "weight": 0.12},
            {"symbol": "GLD", "weight": 0.25},
            {"symbol": "CASH", "weight": 0.10},
        ],
    )
    assert "RSK-AC-003" in mixed  # 25% commodities > 15% (balanced)
    assert "RSK-CONC-005" in mixed  # AAPL directly plus through SPY
    assert "RSK-DQ-005" in mixed  # QQQ contents not known to Quantara
    bonds = _insights(
        client, h, [{"symbol": "AGG", "weight": 0.75}, {"symbol": "CASH", "weight": 0.25}]
    )
    assert "RSK-FIT-004" in bonds  # no growth investments for a balanced profile
    assert "RSK-FIT-005" not in bonds  # 25% cash is within 30%
    cashy = _insights(
        client, h, [{"symbol": "AGG", "weight": 0.4}, {"symbol": "CASH", "weight": 0.6}]
    )
    assert "RSK-FIT-005" in cashy


def test_backtest_period_is_respected(client: TestClient, market: sessionmaker[Session]) -> None:
    make_user(market, "bt@example.test", "investor")
    h = login(client, "bt@example.test")
    pid = _portfolio(
        client, h, [{"symbol": "SPY", "weight": 0.6}, {"symbol": "AGG", "weight": 0.4}], "BT"
    )
    url = f"/api/v1/portfolios/{pid}/backtest"
    full = client.post(url, headers=h, json={"rebalance": "monthly"}).json()
    assert full["available"], full
    assert client.post(url, headers=h, json={"years": 0}).status_code == 422
    assert client.post(url, headers=h, json={"years": 21}).status_code == 422
    one = client.post(url, headers=h, json={"rebalance": "monthly", "years": 1}).json()
    if one["available"]:
        assert one["start"] >= full["start"]
    else:
        assert one["unavailable_reason"]


def _d1() -> Any:
    """EXP-05 case D1: GLD / TLT / XLU / CASH, balanced. XLU is a utilities fund (look-through:
    100% Utilities), the only growth investment, under a 30% industry limit."""
    from quantara.csp.allocation import Group
    from quantara.portfolio.optimize import _Constraints

    c = _Constraints(["GLD", "TLT", "XLU", "CASH"])
    c.weighted.append(("sector:Utilities", "Utilities", {"XLU": 1.0}, 0.30))
    return c, Group


def test_growth_reach_is_exact_and_sees_look_through_limits() -> None:
    """The old heuristic summed per-asset and class caps (XLU: 100%) and missed the 30% industry
    limit, so the 40% growth minimum made the "best fit" infeasible with no explanation."""
    from quantara.portfolio.optimize import _reach

    c, _ = _d1()
    assert _reach(c, ["XLU"]) == pytest.approx(0.30, abs=1e-6)
    assert _reach(c, ["GLD", "TLT"]) == pytest.approx(1.0, abs=1e-6)


def test_conflict_with_a_look_through_limit_is_explained_exactly() -> None:
    """When the growth minimum is not adapted, the deletion filter names both limits and the
    least change to each that restores feasibility (computed, not guessed)."""
    from quantara.portfolio.optimize import _explain

    c, group = _d1()
    c.growth_floor = group("growth", "Growth investments", ("XLU",), lo=0.40, source="policy")
    out = _explain(c, "conflict")
    assert {x.label for x in out.conflict} == {
        "Utilities at most 30%",
        "Growth investments at least 40%",
    }
    texts = {r.constraint_id: r.text for r in out.relaxations}
    assert texts["sector:Utilities"].startswith("Raise the limit on Utilities to 40%")
    assert texts["growth"].startswith("Lower the growth minimum to 30%")
    assert all(r.sufficient for r in out.relaxations)


def test_compatible_limits_give_no_cvx_explanation() -> None:
    from quantara.portfolio.optimize import _explain_cvx

    c, group = _d1()
    c.growth_floor = group("growth", "Growth investments", ("XLU",), lo=0.25, source="policy")
    assert _explain_cvx(c, None, growth=True) is None


def test_suggestion_is_checked_against_the_profile_it_was_built_for(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    """Found while documenting the Growth regression case: a draft built for a stated Growth
    level was re-checked against the user's saved (default) profile, so the optimiser's own mix
    was flagged for limits it was never built under."""
    uid = make_user(market, "stated@example.test", "investor")
    with market() as db:
        v = _run(
            db, uid, {"AAPL": 0.55, "VEA": 0.15, "QQQ": 0.15, "AGG": 0.10, "GLD": 0.05}, "growth"
        )
    assert v.risk is not None
    assert v.risk.profile_class == "growth"
    assert not v.risk.profile_is_default
    lim = load_policy("risk_limits").data["profiles"]["growth"]["equity_max"]
    fit = next(a for a in v.alternatives if a.key == "fit")
    stocks = sum(x.weight for x in fit.weights if CLASS.get(x.symbol) == "equity")
    if stocks <= lim + 1e-6:  # the optimiser kept the limit, so the check must not flag it
        assert "RSK-AC-002" not in {i.rule_id for i in v.risk.insights}


def test_benchmark_returns_tolerate_a_window_that_opens_before_the_first_close() -> None:
    # Regression: a crypto-only window starting on a weekend made the optimiser fail with HTTP 500.
    r = returns_with_gaps(np.array([np.nan, np.nan, 100.0, 100.0, 110.0]))
    assert np.isnan(r[:2]).all()
    np.testing.assert_allclose(r[2:], [0.0, 0.1])
