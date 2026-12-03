"""Golden and property tests: asset-class priors, ETF look-through, personal-finance calculators.

Inputs are synthetic; expected values are closed forms computed independently in the tests.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from quantara.analytics import personal_finance as pf
from quantara.analytics.priors import PriorSpec, bayes_blend, capm_betas, class_prior, tau_for
from quantara.knowledge.policy import load_policy
from quantara.portfolio.lookthrough import (
    AssetMeta,
    IndexHoldings,
    IndexMember,
    look_through,
    trackers_from_policy,
)

# ── Priors ────────────────────────────────────────────────────────────


def test_capm_beta_recovers_a_known_slope() -> None:
    rng = np.random.default_rng(7)
    m = rng.normal(0, 0.01, 500)
    r = np.column_stack([1.5 * m, 0.2 * m + rng.normal(0, 1e-6, 500)])
    b = capm_betas(r, m)
    assert b[0] == pytest.approx(1.5, abs=1e-9)
    assert b[1] == pytest.approx(0.2, abs=1e-3)


def test_class_prior_uses_one_rule_per_asset_class() -> None:
    spec = PriorSpec(equity_risk_premium=0.05, commodity_premium=0.0, crypto_premium=0.0)
    prior, how = class_prior(
        ["QQQ", "AGG", "IEF", "GLD", "BTC/USD", "VNQ"],
        ["equity", "bond", "bond", "commodity", "crypto", "real_estate"],
        [1.2, 0.05, 0.0, 0.3, 1.8, None],
        0.04,
        {"AGG": 0.049, "IEF": None},
        spec,
    )
    assert prior.tolist() == pytest.approx([0.04 + 1.2 * 0.05, 0.049, 0.04, 0.04, 0.04, 0.09])
    assert [h[0] for h in how] == ["capm", "yield", "capm", "commodity", "crypto", "capm"]
    assert "assumed 1" in how[5][1]  # no market data: beta 1, said so


def test_negative_beta_never_gives_a_return_below_cash() -> None:
    prior, _ = class_prior(["X"], ["equity"], [-0.4], 0.03, {}, PriorSpec())
    assert prior[0] == pytest.approx(0.03)


@given(
    hist=st.floats(-0.5, 1.0),
    prior=st.floats(-0.1, 0.3),
    sd=st.floats(0.01, 1.0),
    years=st.floats(0.5, 30),
    tau=st.floats(0.005, 0.2),
)
def test_bayes_blend_is_a_convex_combination(
    hist: float, prior: float, sd: float, years: float, tau: float
) -> None:
    post, w = bayes_blend(
        np.array([hist]), np.array([prior]), np.array([sd]), years, np.array([tau])
    )
    assert 0.0 <= w[0] <= 1.0
    lo, hi = min(hist, prior), max(hist, prior)
    assert lo - 1e-12 <= post[0] <= hi + 1e-12
    # Closed form: precision weights.
    expected = (1 / (sd**2 / years)) / (1 / (sd**2 / years) + 1 / tau**2)
    assert w[0] == pytest.approx(expected)


def test_more_history_and_less_volatility_trust_history_more() -> None:
    tau = tau_for(["equity"], PriorSpec())
    _, w3 = bayes_blend(np.array([0.2]), np.array([0.09]), np.array([0.25]), 3, tau)
    _, w10 = bayes_blend(np.array([0.2]), np.array([0.09]), np.array([0.25]), 10, tau)
    _, calm = bayes_blend(np.array([0.2]), np.array([0.09]), np.array([0.10]), 3, tau)
    assert w3[0] < w10[0]
    assert w3[0] < calm[0]


def test_estimation_policy_is_labelled_as_an_assumption() -> None:
    p = load_policy("estimation")
    assert p.data["label"] == "Quantara policy assumption"
    assert p.data["commodity_premium"] == 0.0


# ── Look-through ──────────────────────────────────────────────────────

INDEX = IndexHoldings(
    "SP500",
    {
        "AAPL": IndexMember(0.08, "Apple", "Information Technology"),
        "MSFT": IndexMember(0.06, "Microsoft", "Information Technology"),
        "JPM": IndexMember(0.02, "JPMorgan", "Financials"),
        "XOM": IndexMember(0.84, "Rest of index (synthetic)", "Energy"),
    },
    "synthetic index, test",
)
META = {
    "AAPL": AssetMeta("AAPL", "Apple", "EQUITY", "equity", "Information Technology"),
    "SPY": AssetMeta("SPY", "SPDR S&P 500", "ETF", "equity", None, "SP500"),
    "QQQ": AssetMeta("QQQ", "Invesco QQQ", "ETF", "equity", None, "NASDAQ100"),
    "XLK": AssetMeta("XLK", "Tech Select", "ETF", "equity", "Information Technology"),
    "AGG": AssetMeta("AGG", "US Aggregate Bond", "ETF", "bond"),
    "GLD": AssetMeta("GLD", "Gold", "ETF", "commodity"),
}


def test_look_through_adds_index_contents_to_direct_holdings() -> None:
    lt = look_through(
        {"AAPL": 0.10, "SPY": 0.50, "QQQ": 0.20, "AGG": 0.15, "GLD": 0.05},
        META,
        {"SP500": INDEX},
        {"SP500": {"SPY"}},
    )
    aapl = lt.company("AAPL")
    assert aapl is not None
    assert aapl.direct == pytest.approx(0.10)
    assert aapl.indirect == pytest.approx(0.50 * 0.08)
    assert aapl.total == pytest.approx(0.14)
    assert aapl.via == ("SPY",)
    it = next(s for s in lt.sectors if s.sector == "Information Technology")
    assert it.direct == pytest.approx(0.10)
    assert it.indirect == pytest.approx(0.50 * 0.14)
    # QQQ's contents are unknown: reported, never treated as zero exposure.
    assert [(u.symbol, u.unknown) for u in lt.unknown] == [("QQQ", "companies and industries")]
    assert lt.unknown_sector_weight == pytest.approx(0.20)
    assert lt.growth_weight == pytest.approx(0.80)
    assert lt.by_class == pytest.approx({"equity": 0.80, "bond": 0.15, "commodity": 0.05})


def test_sector_funds_count_their_sector_but_not_their_companies() -> None:
    lt = look_through({"XLK": 0.3, "AGG": 0.7}, META, {"SP500": INDEX}, {"SP500": {"SPY"}})
    assert lt.sectors[0].sector == "Information Technology"
    assert lt.sectors[0].direct == pytest.approx(0.3)
    assert lt.unknown[0].unknown == "companies"
    assert lt.unknown_sector_weight == 0.0
    assert lt.companies == []


def test_policy_trackers_skip_scalar_settings() -> None:
    tr = trackers_from_policy(load_policy("risk_limits").data)
    assert tr == {"SP500": {"SPY", "IVV", "VOO"}}


# ── Personal finance (closed forms) ───────────────────────────────────


def test_compound_growth_matches_the_annuity_formula() -> None:
    r = pf.compound_growth(1000, 100, 0.06, 10)
    i, n = 0.06 / 12, 120
    expected = 1000 * (1 + i) ** n + 100 * ((1 + i) ** n - 1) / i
    assert r.results["final_balance"] == pytest.approx(expected, abs=0.01)
    assert r.results["total_contributed"] == 13_000
    assert r.path[0] == (0, 1000)
    assert len(r.path) == 11


def test_loan_payment_textbook_value() -> None:
    r = pf.loan_payment(100_000, 0.06, 30)
    assert r.results["monthly_payment"] == pytest.approx(599.55, abs=0.01)
    assert r.path[-1][1] == pytest.approx(0.0, abs=0.05)


def test_savings_goal_round_trips_with_compound_growth() -> None:
    goal = pf.savings_goal(50_000, 8, 0.05, principal=5_000)
    back = pf.compound_growth(5_000, goal.results["monthly_saving"], 0.05, 8)
    assert back.results["final_balance"] == pytest.approx(50_000, abs=1.0)
    assert pf.savings_goal(1000, 5, 0.0).results["monthly_saving"] == pytest.approx(
        1000 / 60, abs=0.01
    )


def test_debt_payoff_inflation_rule_of_72_and_emergency_fund() -> None:
    d = pf.debt_payoff(5_000, 0.20, 200)
    assert 30 <= d.results["months"] <= 33
    assert d.results["total_interest"] > 0
    with pytest.raises(pf.CalcError, match="does not cover"):
        pf.debt_payoff(10_000, 0.24, 150)
    inf = pf.inflation(1_000, 0.03, 10)
    assert inf.results["buying_power_today"] == pytest.approx(1000 / 1.03**10, abs=0.01)
    rule = pf.rule_of_72(0.06)
    assert rule.results["years_rule_of_72"] == 12.0
    assert rule.results["years_exact"] == pytest.approx(math.log(2) / math.log(1.06), abs=0.01)
    ef = pf.emergency_fund(2_500)
    assert (ef.results["target_low"], ef.results["target_high"]) == (7_500, 15_000)


def test_calculator_rejects_nonsense_inputs() -> None:
    for bad in (
        lambda: pf.compound_growth(-1, 0, 0.05, 10),
        lambda: pf.loan_payment(1000, 5.0, 10),  # 500% a year: a percent passed as a decimal
        lambda: pf.compound_growth(100, 0, 0.05, 0),
        lambda: pf.rule_of_72(0),
    ):
        with pytest.raises(pf.CalcError):
            bad()
