"""Return-basis compatibility policy (ADR-030/ADR-031). Property tests over arbitrary mixes."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from quantara.core.basis import BasisInput, OutputKind, assert_comparable, assess
from quantara.core.errors import QuantaraError
from quantara.core.types import PriceBasis, ReturnClass, WarningCode

TR = [PriceBasis.SPLIT_DIVIDEND, PriceBasis.RECONSTRUCTED]
inputs_st = st.lists(
    st.builds(
        BasisInput,
        asset=st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=1, max_size=5),
        basis=st.sampled_from(list(PriceBasis)),
        weight=st.one_of(st.none(), st.floats(0.01, 1.0)),
    ),
    min_size=1,
    max_size=12,
)


def test_mixed_return_optimisation_is_refused() -> None:
    a = assess(
        OutputKind.RETURN_OPTIMIZATION,
        [
            BasisInput("SPY", PriceBasis.SPLIT_DIVIDEND, 0.5),
            BasisInput("KO", PriceBasis.SPLIT_ONLY, 0.5),
        ],
    )
    assert not a.allowed
    assert a.effective_class is ReturnClass.MIXED
    assert a.price_only_assets == ("KO",)
    with pytest.raises(QuantaraError) as exc:
        a.raise_if_refused()
    assert exc.value.code == "DATA_BASIS_INCOMPATIBLE"


def test_mixed_refusal_cannot_be_overridden() -> None:
    a = assess(
        OutputKind.RETURN_OPTIMIZATION,
        [BasisInput("SPY", PriceBasis.SPLIT_DIVIDEND), BasisInput("KO", PriceBasis.SPLIT_ONLY)],
        allow_price_return=True,
    )
    assert not a.allowed


def test_all_price_return_optimisation_needs_opt_in() -> None:
    inputs = [BasisInput("KO", PriceBasis.SPLIT_ONLY), BasisInput("PEP", PriceBasis.SPLIT_ONLY)]
    assert not assess(OutputKind.RETURN_OPTIMIZATION, inputs).allowed
    opted = assess(OutputKind.RETURN_OPTIMIZATION, inputs, allow_price_return=True)
    assert opted.allowed
    assert opted.warnings[0].code is WarningCode.DATA_BASIS_PRICE_ONLY


def test_zero_weight_price_only_asset_does_not_participate() -> None:
    a = assess(
        OutputKind.RETURN_OPTIMIZATION,
        [
            BasisInput("SPY", PriceBasis.SPLIT_DIVIDEND, 1.0),
            BasisInput("KO", PriceBasis.SPLIT_ONLY, 0.0),
        ],
    )
    assert a.allowed
    assert a.effective_class is ReturnClass.TOTAL_RETURN


def test_headline_requires_single_total_return_basis() -> None:
    same = [
        BasisInput("SPY", PriceBasis.SPLIT_DIVIDEND),
        BasisInput("TLT", PriceBasis.SPLIT_DIVIDEND),
    ]
    assert assess(OutputKind.HEADLINE_EXPERIMENT, same).allowed
    two_tr = [
        BasisInput("SPY", PriceBasis.SPLIT_DIVIDEND),
        BasisInput("TLT", PriceBasis.RECONSTRUCTED),
    ]
    assert not assess(OutputKind.HEADLINE_EXPERIMENT, two_tr).allowed


@given(inputs_st)
def test_risk_only_is_never_refused(inputs: list[BasisInput]) -> None:
    active = [i for i in inputs if i.participates()]
    a = assess(OutputKind.RISK_ONLY, inputs)
    assert a.allowed == bool(active)


@given(inputs_st)
def test_price_only_assets_always_disclosed(inputs: list[BasisInput]) -> None:
    for kind in OutputKind:
        a = assess(kind, inputs, allow_price_return=True)
        expected = {
            i.asset for i in inputs if i.participates() and i.basis is PriceBasis.SPLIT_ONLY
        }
        assert set(a.price_only_assets) == expected
        assert bool(a.warnings) == bool(expected)


@given(inputs_st)
def test_optimisation_never_allows_mixed(inputs: list[BasisInput]) -> None:
    a = assess(OutputKind.RETURN_OPTIMIZATION, inputs, allow_price_return=True)
    if a.effective_class is ReturnClass.MIXED:
        assert not a.allowed


@given(inputs_st)
def test_coverage_sums_to_one_and_is_order_invariant(inputs: list[BasisInput]) -> None:
    a = assess(OutputKind.RISK_ONLY, inputs)
    b = assess(OutputKind.RISK_ONLY, list(reversed(inputs)))
    if a.coverage:
        assert sum(a.coverage.values()) == pytest.approx(1.0)
    assert a.coverage == pytest.approx(b.coverage)
    assert a.allowed == b.allowed
    assert a.effective_class == b.effective_class


@given(st.lists(st.sampled_from(TR), min_size=1, max_size=10))
def test_total_return_only_optimisation_is_allowed(bases: list[PriceBasis]) -> None:
    inputs = [BasisInput(f"A{i}", b) for i, b in enumerate(bases)]
    assert assess(OutputKind.RETURN_OPTIMIZATION, inputs).allowed


def test_comparisons_require_one_non_mixed_class() -> None:
    assert_comparable([ReturnClass.TOTAL_RETURN, ReturnClass.TOTAL_RETURN])
    for bad in (
        [ReturnClass.TOTAL_RETURN, ReturnClass.PRICE_RETURN],
        [ReturnClass.MIXED, ReturnClass.MIXED],
        [ReturnClass.TOTAL_RETURN, None],
    ):
        with pytest.raises(QuantaraError):
            assert_comparable(bad)
