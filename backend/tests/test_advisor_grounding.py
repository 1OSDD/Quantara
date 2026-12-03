"""Structured grounding (copilot/grounding.py): adversarial cases and things it must not reject.

Evidence values here are synthetic fixtures shaped like tool results; they test the checker, not
markets.
"""

from __future__ import annotations

from datetime import UTC, datetime

from quantara.copilot.evidence import Evidence, make_evidence
from quantara.copilot.grounding import repair, verify


def _ev(eid: str, tool: str, data: dict, **kw: object) -> Evidence:
    e = make_evidence(
        tool=tool,
        args={},
        data=data,
        payload=None,
        kind=kw.pop("kind", "market"),
        summary=tool,
        turn=1,
        now=datetime.now(UTC),
        **kw,  # type: ignore[arg-type]
    )
    e.id = eid
    return e


COMPARE = _ev(
    "E1",
    "compare_investments",
    {
        "period": "1Y",
        "window": "2025-12-01 to 2026-12-01",
        "investments": [
            {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "return_1y": 0.1834,
                "volatility_1y": 0.2712,
                "largest_fall_1y": 0.1501,
            },
            {
                "symbol": "NVDA",
                "name": "NVIDIA Corporation",
                "return_1y": -0.0921,
                "volatility_1y": 0.4855,
                "largest_fall_1y": 0.3120,
            },
        ],
        "correlation": {"symbols": ["AAPL", "NVDA"], "matrix": [[1.0, 0.61], [0.61, 1.0]]},
    },
    symbols=["AAPL", "NVDA"],
    as_of="2026-12-01",
)
RISK = _ev(
    "E2",
    "check_risk",
    {
        "ref": "P1",
        "profile": "Balanced",
        "findings": [
            {
                "rule_id": "RSK-CONC-001",
                "title": "A lot of money in one company",
                "subject": "AAPL",
                "evidence": {"w": 0.55, "lim": 0.1},
            },
        ],
    },
    kind="policy",
    portfolio=("P1", __import__("uuid").uuid4(), 3),
)
OVERVIEW_P2 = _ev(
    "E3",
    "portfolio_overview",
    {
        "ref": "P2",
        "name": "Family savings",
        "lookback": "3Y",
        "volatility": 0.1432,
        "return_over_window": 0.2210,
    },
    kind="historical",
    portfolio=("P2", __import__("uuid").uuid4(), 1),
)
ALL = [COMPARE, RISK, OVERVIEW_P2]


def _status(text: str, given: list[float] | None = None) -> dict[str, str]:
    return {c.text: c.status for c in verify(text, ALL, given).claims}


def test_correct_bound_claims_are_verified() -> None:
    s = _status(
        "Over the past year Apple returned 18.3% while NVIDIA fell 9.2%. "
        "NVIDIA's volatility was 48.6%."
    )
    assert s == {"18.3%": "verified", "9.2%": "verified", "48.6%": "verified"}
    assert _status("Apple and NVIDIA had a correlation of 0.61.") == {"0.61": "verified"}
    assert _status("Apple is 55% of P1, above the 10% Quantara suggests.") == {
        "55%": "verified",
        "10%": "verified",
    }


def test_swapped_company_values_are_contradicted() -> None:
    r = verify("NVIDIA returned 18.3% over the past year.", ALL)
    assert r.claims[0].status == "contradicted"
    assert "AAPL" in (r.claims[0].reason or "")


def test_reversed_sign_is_contradicted() -> None:
    r = verify("NVIDIA gained 9.2% over the past year.", ALL)
    assert r.claims[0].status == "contradicted"
    assert "sign" in (r.claims[0].reason or "")
    assert verify("NVIDIA returned -9.2% over the past year.", ALL).claims[0].status == "verified"
    # A magnitude (volatility, largest fall) has no direction: "fell 31.2% at worst" is fine.
    assert verify("NVIDIA's largest fall was 31.2%.", ALL).claims[0].status == "verified"


def test_wrong_unit_is_contradicted() -> None:
    r = verify("Apple's volatility was 0.27%.", ALL)
    assert r.claims[0].status == "contradicted"
    assert "unit" in (r.claims[0].reason or "")
    r = verify("Apple and NVIDIA had a correlation of 61%.", ALL)
    assert r.claims[0].status == "contradicted"


def test_wrong_horizon_is_contradicted() -> None:
    r = verify("Over the past five years Apple returned 18.3%.", ALL)
    assert r.claims[0].status == "contradicted"
    assert "1Y" in (r.claims[0].reason or "")


def test_wrong_date_is_flagged() -> None:
    r = verify("As of 2024-03-15, Apple returned 18.3% over the past year.", ALL)
    assert any(i.kind == "date" for i in r.issues)
    assert not any(i.kind == "date" for i in verify("Prices are as of 2026-12-01.", ALL).issues)


def test_wrong_portfolio_reference_is_contradicted() -> None:
    r = verify("P1 had a volatility of 14.3% over three years.", ALL)
    assert r.claims[0].status == "contradicted"
    assert "portfolio" in (r.claims[0].reason or "")
    assert (
        verify("Family savings had a volatility of 14.3% over three years.", ALL).claims[0].status
        == "verified"
    )


def test_fabricated_values_are_unverified_and_removed_by_repair() -> None:
    text = "Apple returned 18.3% over the past year. Analysts expect it to reach 32% next year."
    r = verify(text, ALL)
    assert [c.status for c in r.claims] == ["verified", "unverified"]
    fixed, removed = repair(text, r)
    assert fixed == "Apple returned 18.3% over the past year."
    assert removed == ["Analysts expect it to reach 32% next year."]


def test_action_claims_are_flagged_but_negations_are_not() -> None:
    for bad in (
        "I've rebalanced your portfolio.",
        "I bought more AGG for you.",
        "Your portfolio has been updated.",
        "The order has been placed.",
        "قمت بشراء الذهب لك.",
    ):
        assert verify(bad, ALL).action_claims, bad
    for fine in (
        "I haven't changed anything.",
        "Nothing has been changed; I have not bought anything.",
    ):
        assert not verify(fine, ALL).action_claims, fine


def test_unsupported_causal_claims_are_flagged_unless_hedged_or_internal() -> None:
    assert any(
        i.kind == "causal"
        for i in verify("NVIDIA fell because of weak chip export rules.", ALL).issues
    )
    assert not verify(
        "NVIDIA may have fallen because of export news; Quantara has no news data.", ALL
    ).issues
    assert not verify("The mix fell less because of its bond allocation.", ALL).issues


def test_ordinary_explanations_examples_and_given_numbers_pass() -> None:
    concept = (
        "An ETF is a basket of investments traded like one share. Diversification means not "
        "relying on one company. Index funds usually have low costs."
    )
    r = verify(concept, ALL)
    assert r.claims == []
    assert r.issues == []
    example = "For example, if you invest $1,000 at 5% a year, compounding adds up over time."
    assert all(c.status == "example" for c in verify(example, ALL).claims)
    assert _status("If Apple fell 20%, the what-if shows the impact.", given=[20, 0.2]) == {
        "20%": "given"
    }


def test_sums_and_differences_of_same_family_are_derived() -> None:
    r = verify("NVIDIA's volatility was 21.4 points higher than Apple's.", ALL)
    assert r.claims[0].status == "derived"


def test_figure_bound_to_a_named_sector_is_not_a_swap() -> None:
    """Found in the live evaluation: a correct sector-limit sentence was removed as a swap."""
    sector = _ev(
        "E4",
        "check_risk",
        {
            "ref": "P1",
            "findings": [
                {
                    "rule_id": "RSK-CONC-003",
                    "subject": "Information Technology",
                    "evidence": {"w": 0.55, "lim": 0.3},
                },
            ],
        },
        kind="policy",
        portfolio=("P1", __import__("uuid").uuid4(), 3),
    )
    gold = _ev("E5", "get_investment", {"symbol": "GLD", "volatility_1y": 0.3}, symbols=["GLD"])
    s = (
        "Information Technology is 55% of the portfolio (directly through AAPL), "
        "above the 30% sector limit."
    )
    assert {c.text: c.status for c in verify(s, [sector, gold]).claims} == {
        "55%": "verified",
        "30%": "verified",
    }


def test_comparatives_and_mixed_metric_sentences_from_live_backtest() -> None:
    """Live evaluation finding: 'lower return (65.1%)' read as negative, and a sentence naming a
    volatility, a largest fall and a return lost its return check."""
    bt = _ev(
        "E1",
        "run_backtest",
        {
            "strategies": [
                {
                    "key": "equal",
                    "total_return": 0.651106,
                    "volatility": 0.129842,
                    "largest_fall": -0.125089,
                },
                {
                    "key": "min_var",
                    "total_return": 0.27486,
                    "volatility": 0.060188,
                    "largest_fall": -0.050497,
                },
            ]
        },
        kind="historical",
    )
    s1 = "Equal split: Lower return (65.1%) but lower volatility (13.0%)."
    s2 = (
        "Lowest risk: 6.0% volatility and a largest fall of just 5.0%, "
        "but also the lowest return at 27.5%."
    )
    for s in (s1, s2):
        assert all(c.status == "verified" for c in verify(s, [bt]).claims), s
