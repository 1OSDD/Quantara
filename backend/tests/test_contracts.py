"""Typed financial and provider contracts; settings and log redaction; ids; calendar."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from quantara.core.config import Settings
from quantara.core.ids import uuid7
from quantara.core.logging import REDACTED, SecretRedactor
from quantara.core.types import (
    Freshness,
    Metric,
    PriceBasis,
    ReturnClass,
    Source,
    Unit,
    worst_freshness,
)
from quantara.data.calendar import market_status
from quantara.data.contracts import (
    Adjustment,
    CorporateAction,
    DailyBar,
    MarketDataProvider,
    ProviderCapabilities,
)
from quantara.data.registry import REGISTRY
from tests.conftest import make_test_settings

AS_OF = date(2026, 11, 27)


# ── Metric wrapper ───────────────────────────────────────────────────────────


def test_unavailable_metric_has_no_value_and_a_reason() -> None:
    m = Metric.unavailable(Unit.RATIO, "provider down")
    assert m.value is None
    assert m.freshness is Freshness.UNAVAILABLE
    with pytest.raises(ValidationError, match="must not carry a value"):
        Metric(
            value=0.1,
            unit=Unit.RATIO,
            as_of=AS_OF,
            freshness=Freshness.UNAVAILABLE,
            source=Source(),
            unavailable_reason="x",
        )
    with pytest.raises(ValidationError, match="state a reason"):
        Metric(
            value=None,
            unit=Unit.RATIO,
            as_of=None,
            freshness=Freshness.UNAVAILABLE,
            source=Source(),
        )


def test_value_without_freshness_state_is_rejected() -> None:
    with pytest.raises(ValidationError, match="UNAVAILABLE"):
        Metric(
            value=None,
            unit=Unit.RATIO,
            as_of=AS_OF,
            freshness=Freshness.END_OF_DAY,
            source=Source(),
        )


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_non_finite_metric_rejected(bad: float) -> None:
    with pytest.raises(ValidationError, match="finite"):
        Metric(
            value=bad, unit=Unit.RATIO, as_of=AS_OF, freshness=Freshness.END_OF_DAY, source=Source()
        )


def test_return_derived_metric_requires_basis() -> None:
    with pytest.raises(ValidationError, match="ADR-030"):
        Metric(
            value=0.12,
            unit=Unit.RATIO,
            as_of=AS_OF,
            freshness=Freshness.END_OF_DAY,
            source=Source(provider="tiingo"),
            return_derived=True,
        )
    ok = Metric(
        value=0.12,
        unit=Unit.RATIO,
        as_of=AS_OF,
        freshness=Freshness.END_OF_DAY,
        source=Source(provider="tiingo", basis=PriceBasis.SPLIT_DIVIDEND),
        return_derived=True,
    )
    assert ok.source.basis is not None
    assert ok.source.basis.return_class is ReturnClass.TOTAL_RETURN


def test_basis_labels_and_classes() -> None:
    assert PriceBasis.SPLIT_ONLY.return_class is ReturnClass.PRICE_RETURN
    assert PriceBasis.RECONSTRUCTED.return_class is ReturnClass.TOTAL_RETURN
    assert "excludes dividends" in PriceBasis.SPLIT_ONLY.label


def test_worst_freshness_and_replay_dominance() -> None:
    assert worst_freshness([]) is None
    assert (
        worst_freshness([Freshness.LIVE, Freshness.STALE, Freshness.END_OF_DAY]) is Freshness.STALE
    )
    assert worst_freshness([Freshness.UNAVAILABLE, Freshness.REPLAY]) is Freshness.REPLAY


# ── Provider contracts ───────────────────────────────────────────────────────


def test_adjustment_maps_to_basis_without_assuming_reconstruction() -> None:
    assert Adjustment.RAW.price_basis() is None
    assert Adjustment.SPLIT.price_basis() is PriceBasis.SPLIT_ONLY
    assert Adjustment.SPLIT_DIVIDEND.price_basis() is PriceBasis.SPLIT_DIVIDEND


def test_daily_bar_rejects_inconsistent_ohlc() -> None:
    with pytest.raises(ValidationError, match="OHLC"):
        DailyBar(session_date=AS_OF, open=10, high=9, low=8, close=9.5, volume=1)
    with pytest.raises(ValidationError):
        DailyBar(session_date=AS_OF, open=0, high=1, low=0, close=1, volume=1)


def test_corporate_action_shape() -> None:
    with pytest.raises(ValidationError):
        CorporateAction(symbol="X", ex_date=AS_OF, kind="cash_dividend")
    CorporateAction(symbol="X", ex_date=AS_OF, kind="split", ratio=4.0)


@pytest.mark.parametrize("cap", REGISTRY, ids=lambda c: c.provider_id)
def test_registry_declarations_are_well_formed(cap: ProviderCapabilities) -> None:
    assert cap.sources, "every declaration cites its sources"
    assert all(v in {"V", "S", "U"} for v in cap.verification.values())
    if cap.live_stream == "iex":
        assert cap.max_stream_symbols is not None


class _FakeProvider:
    """Test double implementing the protocol shape; it is never wired into the app."""

    capabilities = REGISTRY[0]

    async def get_daily_bars(self, symbols: Any, start: Any, end: Any, adjustment: Any) -> Any: ...
    async def get_latest(self, symbols: Any) -> Any: ...
    def stream(self, symbols: Any) -> Any: ...
    async def get_corporate_actions(self, symbols: Any, start: Any, end: Any) -> Any: ...
    async def list_assets(self) -> Any: ...
    async def health(self) -> Any: ...


def test_protocol_is_structural() -> None:
    assert isinstance(_FakeProvider(), MarketDataProvider)


# ── Settings and secret hygiene ──────────────────────────────────────────────


def test_secrets_never_in_repr_and_redacted_in_logs() -> None:
    s = make_test_settings(ALPACA_API_SECRET_KEY="alpaca-secret-value-xyz")
    assert "alpaca-secret-value-xyz" not in repr(s)
    redactor = SecretRedactor(s.secret_values())
    event = redactor(
        None,
        "info",
        {
            "event": "calling provider with alpaca-secret-value-xyz",
            "api_key": "anything",
            "nested": {"password": "p", "ok": "quantara_dev in dsn"},
        },
    )
    rendered = json.dumps(event)
    assert "alpaca-secret-value-xyz" not in rendered
    assert event["api_key"] == REDACTED
    assert event["nested"]["password"] == REDACTED
    assert "quantara_dev" not in rendered  # DB password component redacted too


def test_only_role_all_is_supported() -> None:
    with pytest.raises(ValidationError, match="ADR-029"):
        Settings(_env_file=None, QUANTARA_ROLE="worker")  # type: ignore[call-arg]


def test_production_requires_secret_key() -> None:
    s = make_test_settings(QUANTARA_ENV="production", QUANTARA_SECRET_KEY="")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        s.require_runtime_secrets()


# ── ids ──────────────────────────────────────────────────────────────────────


def test_uuid7_version_variant_and_ordering() -> None:
    ids = [uuid7() for _ in range(200)]
    assert all(u.version == 7 and u.variant == uuid.RFC_4122 for u in ids)
    ts = [u.int >> 80 for u in ids]
    assert ts == sorted(ts)


# ── market calendar (computed from the exchange schedule, not market data) ────


@pytest.mark.parametrize(
    ("utc", "state", "reason"),
    [
        (datetime(2026, 12, 1, 15, 0, tzinfo=UTC), "open", "session"),  # Tue 10:00 ET
        (datetime(2026, 12, 1, 13, 0, tzinfo=UTC), "closed", "pre_open"),  # 08:00 ET
        (datetime(2026, 12, 1, 22, 0, tzinfo=UTC), "closed", "after_close"),  # 17:00 ET
        (datetime(2026, 11, 28, 16, 0, tzinfo=UTC), "closed", "weekend"),  # Saturday
        (datetime(2026, 11, 26, 16, 0, tzinfo=UTC), "closed", "holiday"),  # Thanksgiving
        (datetime(2026, 12, 25, 16, 0, tzinfo=UTC), "closed", "holiday"),  # Christmas
    ],
)
def test_market_status(utc: datetime, state: str, reason: str) -> None:
    s = market_status(utc)
    assert (s.state, s.reason) == (state, reason)
    assert s.next_open_et > s.now_et


def test_day_after_thanksgiving_is_an_early_close() -> None:
    s = market_status(datetime(2026, 11, 27, 16, 0, tzinfo=UTC))  # 11:00 ET
    assert s.state == "open"
    assert s.is_early_close
    assert s.next_close_et.hour == 13
