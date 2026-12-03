"""Return-basis compatibility policy (ADR-030, refined by ADR-031).

Pure and deterministic. Every multi-asset computation states what kind of output it produces;
this module decides whether the inputs' price bases may be combined and what must be disclosed.

Policy summary (docs/FINANCIAL_MODELS.md §1.1):

- RISK_ONLY: always allowed; price-return inputs add a warning.
- MEAN_DESCRIPTIVE: always allowed; price-return inputs add a warning and the result's
  effective class (price return or mixed) is reported.
- RETURN_OPTIMIZATION: all total return -> allowed; all price return -> refused unless the
  caller opts in (then warned); mixed -> **always refused**.
- COMPARISON (``assert_comparable``): every compared result must share one non-mixed class.
- HEADLINE_EXPERIMENT: every series must share one identical total-return basis.

Rationale: price-return series understate the expected return of dividend payers by roughly
their dividend yield, so a return-sensitive optimiser fed a mix would systematically tilt away
from dividend payers. That is a silent comparison of incompatible estimates and is refused.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from quantara.core.errors import ErrorCode, QuantaraError
from quantara.core.types import MetricWarning, PriceBasis, ReturnClass, WarningCode


class OutputKind(StrEnum):
    RISK_ONLY = "risk_only"  # vol, correlation, VaR/CVaR, beta, risk contributions, HHI, DR
    MEAN_DESCRIPTIVE = "mean_descriptive"  # Sharpe, Sortino, CAGR, realised performance
    RETURN_OPTIMIZATION = "return_optimization"  # O2-O5, O7, utility ranking, backtests of these
    HEADLINE_EXPERIMENT = "headline_experiment"  # EXP-01..03 and any reported evaluation


@dataclass(frozen=True, slots=True)
class BasisInput:
    """One asset entering a computation. ``weight=None`` means a candidate with unknown weight."""

    asset: str
    basis: PriceBasis
    weight: float | None = None

    def participates(self) -> bool:
        return self.weight is None or self.weight != 0.0


class BasisAssessment(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: OutputKind
    effective_class: ReturnClass | None
    coverage: dict[PriceBasis, float]  # share of participating weight (or count) per basis
    price_only_assets: tuple[str, ...]
    allowed: bool
    warnings: tuple[MetricWarning, ...]
    refusal_reason: str | None = None

    def raise_if_refused(self) -> None:
        if not self.allowed:
            raise QuantaraError(
                ErrorCode.DATA_BASIS_INCOMPATIBLE,
                self.refusal_reason or "Incompatible return bases",
                status=422,
                extra={"price_only_assets": list(self.price_only_assets), "kind": self.kind},
            )


def effective_class(bases: Sequence[PriceBasis]) -> ReturnClass | None:
    classes = {b.return_class for b in bases}
    if not classes:
        return None
    if len(classes) == 1:
        return classes.pop()
    return ReturnClass.MIXED


def _coverage(inputs: Sequence[BasisInput]) -> dict[PriceBasis, float]:
    use_weights = all(i.weight is not None for i in inputs)
    totals: dict[PriceBasis, float] = {}
    for item in inputs:
        share = abs(item.weight) if (use_weights and item.weight is not None) else 1.0
        totals[item.basis] = totals.get(item.basis, 0.0) + share
    denom = sum(totals.values())
    if denom == 0.0:
        return {}
    return {basis: amount / denom for basis, amount in sorted(totals.items())}


def assess(
    kind: OutputKind,
    inputs: Sequence[BasisInput],
    *,
    allow_price_return: bool = False,
) -> BasisAssessment:
    """Decide whether ``inputs`` may be combined for an output of ``kind``."""
    active = [i for i in inputs if i.participates()]
    price_only = tuple(sorted({i.asset for i in active if i.basis is PriceBasis.SPLIT_ONLY}))
    eff = effective_class([i.basis for i in active])
    coverage = _coverage(active)

    warnings: list[MetricWarning] = []
    if price_only:
        warnings.append(
            MetricWarning(
                code=WarningCode.DATA_BASIS_PRICE_ONLY,
                message=(
                    "Price-return series (dividends excluded) for: "
                    + ", ".join(price_only)
                    + ". Expected returns of these assets are understated by roughly their "
                    "dividend yield."
                ),
                assets=price_only,
            )
        )

    allowed = True
    reason: str | None = None

    if kind is OutputKind.RETURN_OPTIMIZATION:
        if eff is ReturnClass.MIXED:
            allowed = False
            reason = (
                "Return-sensitive optimisation cannot mix total-return and price-return "
                "series. Upgrade the price-return assets to total return (ADR-030), exclude "
                "them, or use a risk-only objective (min-variance, risk parity, HRP)."
            )
        elif eff is ReturnClass.PRICE_RETURN and not allow_price_return:
            allowed = False
            reason = (
                "All candidates are price-return series. Return-sensitive optimisation on "
                "price return requires an explicit opt-in and is labelled as such."
            )
    elif kind is OutputKind.HEADLINE_EXPERIMENT:
        bases = {i.basis for i in active}
        if len(bases) != 1 or next(iter(bases)).return_class is not ReturnClass.TOTAL_RETURN:
            allowed = False
            reason = (
                "Headline experiments require every series to share one total-return basis "
                f"(found: {sorted(b.value for b in bases) or 'none'})."
            )

    if not active:
        allowed = False
        reason = "No participating assets."

    return BasisAssessment(
        kind=kind,
        effective_class=eff,
        coverage=coverage,
        price_only_assets=price_only,
        allowed=allowed,
        warnings=tuple(warnings),
        refusal_reason=reason,
    )


def assert_comparable(classes: Sequence[ReturnClass | None]) -> None:
    """Mean-dependent comparisons (alternative vs alternative, portfolio vs benchmark) must
    share one non-mixed return class. Raises ``DATA_BASIS_INCOMPATIBLE`` otherwise."""
    present = set(classes)
    if None in present or ReturnClass.MIXED in present or len(present) != 1:
        raise QuantaraError(
            ErrorCode.DATA_BASIS_INCOMPATIBLE,
            "Return-based comparison requires all results to share one return class "
            f"(got {sorted(str(c) for c in present)}).",
            status=422,
        )
