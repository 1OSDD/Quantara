"""Advisor 2.0 tools and views against the database, plus streaming and cancellation.

Every tool is called through the same validation path the model uses, and every view the
registry allows for that tool is rendered and round-tripped through the ContentBlock contract.
Price rows are the synthetic fixtures from test_advisor.py.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from quantara.copilot import service as svc
from quantara.copilot.blocks import VIEWS, BlockError, ContentBlock, render
from quantara.copilot.evidence import Conversation, ConversationStore, make_evidence
from quantara.copilot.gateway import ModelReply
from quantara.copilot.tools import TOOLS, ToolContext, ToolError, call, portfolio_refs
from quantara.governance.auth import AuthContext
from quantara.governance.models import AppUser, DecisionRecord
from quantara.governance.rbac import Role
from quantara.portfolio.models import Proposal
from tests.helpers import login, make_user
from tests.test_advisor import FakeGateway, _portfolio, _say, _tool

pytestmark = pytest.mark.db
BLOCK = TypeAdapter(ContentBlock)


def _auth(db: Session, email: str) -> AuthContext:
    u = db.scalars(select(AppUser).where(AppUser.email == email)).one()
    return AuthContext(
        user_id=u.id,
        email=u.email,
        display_name=u.display_name,
        pseudonym_id=u.pseudonym_id,
        roles=frozenset({Role.INVESTOR}),
        session_id="s",
        csrf_token="c",
    )


def _investor(client: TestClient, factory: sessionmaker[Session]) -> dict[str, str]:
    make_user(factory, "tools@example.test", "investor")
    h = login(client, "tools@example.test")
    pid = _portfolio(
        client,
        h,
        [
            {"symbol": "AAPL", "weight": 0.40},
            {"symbol": "SPY", "weight": 0.20},
            {"symbol": "AGG", "weight": 0.20},
            {"symbol": "GLD", "weight": 0.10},
            {"symbol": "CASH", "weight": 0.10},
        ],
        "Growth test",
    )
    pr = client.post(
        f"/api/v1/portfolios/{pid}/proposals",
        headers=h,
        json={
            "holdings": [
                {"symbol": "AAPL", "weight": 0.30},
                {"symbol": "SPY", "weight": 0.30},
                {"symbol": "AGG", "weight": 0.30},
                {"symbol": "CASH", "weight": 0.10},
            ],
            "summary": "v2",
        },
    )
    client.post(f"/api/v1/proposals/{pr.json()['id']}/approve", headers=h)
    return h


SWEEP: list[tuple[str, dict[str, Any]]] = [
    ("list_portfolios", {}),
    ("get_profile", {}),
    ("search_investments", {"query": "apple"}),
    ("get_investment", {"symbol": "NVDA"}),
    ("compare_investments", {"symbols": ["AAPL", "NVDA"], "period": "1Y"}),
    ("compare_investments", {"symbols": ["GLD", "BTC/USD"], "period": "1Y"}),
    ("market_movers", {"scope": "stocks", "direction": "up", "metric": "return_1y", "limit": 3}),
    ("portfolio_overview", {"portfolio": "P1", "lookback": "1Y"}),
    ("get_exposures", {"portfolio": "P1"}),
    ("check_risk", {"portfolio": "P1"}),
    ("suggest_improvements", {"portfolio": "P1", "goal": "fit", "lookback": "1Y"}),
    ("compare_allocations", {"portfolio": "P1", "alternative": "equal", "lookback": "1Y"}),
    ("compare_versions", {"portfolio": "P1", "version_a": 1, "version_b": 2}),
    ("run_scenario", {"portfolio": "P1", "shocks": {"AAPL": -0.2}, "lookback": "1Y"}),
    ("past_crises", {"portfolio": "P1"}),
    ("run_backtest", {"portfolio": "P1", "rebalance": "quarterly", "years": 1}),
    ("build_portfolio", {"goal": "growth", "risk_level": "growth", "horizon_years": 15}),
    ("explain_rule", {"rule_id": "RSK-CONC-001"}),
    ("explain_rule", {"topic": "look_through"}),
    (
        "finance_calculator",
        {
            "calc": "compound_growth",
            "principal": 1000,
            "monthly": 200,
            "annual_rate": 0.06,
            "years": 10,
        },
    ),
    ("recall_evidence", {"evidence": "E1"}),
    ("remember_preference", {"key": "exclusions", "value": "no crypto"}),
]


def test_every_tool_runs_and_every_allowed_view_validates(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    _investor(client, market)
    with market() as db:
        ctx = _auth(db, "tools@example.test")
        conv = Conversation(
            id="t", user_id=ctx.user_id, created=datetime.now(UTC), last_used=datetime.now(UTC)
        )
        now = datetime.now(UTC)
        tc = ToolContext(
            db=db,
            ctx=ctx,
            now=now,
            refs=portfolio_refs(db, ctx.user_id),
            default_ref="P1",
            conv=conv,
        )
        rendered: dict[str, list[str]] = {}
        failed: list[str] = []
        ids: dict[str, str] = {}

        def run(name: str, args: dict[str, Any]) -> str:
            res = call(tc, name, args)
            json.dumps(res.data, allow_nan=False)  # what the model sees is strict JSON
            ev = conv.add(
                make_evidence(
                    tool=name,
                    args=args,
                    data=res.data,
                    payload=res.payload,
                    kind=res.kind,
                    summary=res.summary or name,
                    turn=1,
                    portfolio=res.portfolio,
                    symbols=res.symbols,
                    as_of=res.as_of,
                    now=now,
                )
            )
            for view, (tools, _r, _o) in VIEWS.items():
                if name not in tools:
                    continue
                try:
                    blk = render(view, [ev.id], {}, conv)
                except BlockError as e:
                    failed.append(f"{name}->{view}: {e}")
                    continue
                BLOCK.validate_python(blk.model_dump(mode="json"))
                rendered.setdefault(name, []).append(view)
            ids[name] = ev.id
            return ev.id

        for name, args in SWEEP:
            run(name, args)
        draft = ids["build_portfolio"]
        run("propose_new_portfolio", {"draft_evidence": draft, "name": "Growth draft"})
        tc.proposals_made = 0
        run(
            "propose_change",
            {"portfolio": "P1", "alternative": "fit", "from_evidence": ids["suggest_improvements"]},
        )
        assert {t.name for t in TOOLS} <= {n for n, _ in SWEEP} | {
            "propose_new_portfolio",
            "propose_change",
        }
        assert not failed, failed
        # Each tool with a visual has at least its default view.
        assert "scenario" in rendered["run_scenario"]
        assert "scenario_control" in rendered["run_scenario"]
        assert "frontier" in rendered["suggest_improvements"]
        assert "heatmap" in rendered["compare_investments"]
        assert conv.preferences == {"exclusions": "no crypto"}
        # Scenario: the asked move is separated from the modelled knock-on effect.
        scen = conv.get(ids["run_scenario"])
        assert scen is not None
        assert "direct_impact" in scen.data
        assert "modelled_knock_on_impact" in scen.data
        # Both proposals are pending; nothing was applied.
        props = db.scalars(select(Proposal).where(Proposal.source == "copilot")).all()
        assert sorted(p.status for p in props) == ["pending", "pending"]
        new = next(p for p in props if p.rationale.get("draft"))
        assert new.rationale["evidence"] == ids["build_portfolio"]


def test_tool_errors_are_model_readable(client: TestClient, market: sessionmaker[Session]) -> None:
    _investor(client, market)
    with market() as db:
        ctx = _auth(db, "tools@example.test")
        conv = Conversation(
            id="t", user_id=ctx.user_id, created=datetime.now(UTC), last_used=datetime.now(UTC)
        )
        tc = ToolContext(
            db=db,
            ctx=ctx,
            now=datetime.now(UTC),
            refs=portfolio_refs(db, ctx.user_id),
            default_ref=None,
            conv=conv,
        )
        for name, args, code in (
            ("get_investment", {"symbol": "NOPE"}, "NOT_FOUND"),
            ("check_risk", {"portfolio": "P7"}, "UNKNOWN_PORTFOLIO"),
            ("compare_investments", {"symbols": ["AAPL"]}, "INVALID_ARGS"),
            (
                "finance_calculator",
                {"calc": "loan_payment", "principal": 1000, "annual_rate": 5, "years": 10},
                "INVALID_ARGS",
            ),
            ("propose_new_portfolio", {"draft_evidence": "E99", "name": "x"}, "NOT_FOUND"),
            ("run_backtest", {"portfolio": "P1", "years": 40}, "INVALID_ARGS"),
        ):
            with pytest.raises(ToolError) as e:
                call(tc, name, args)
            assert e.value.code == code, (name, e.value.code, e.value.message)
            assert "Traceback" not in e.value.message


# ── Streaming and cancellation ────────────────────────────────────────


def _events(raw: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for chunk in raw.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in chunk.splitlines() if ": " in line)
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_stream_sends_ack_real_progress_then_the_verified_answer(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h = _investor(client, market)
    fake = FakeGateway(
        [
            _tool("check_risk", {"portfolio": "P1"}),
            _say("The checks found issues.\n[[viz risk E1]]"),
        ]
    )
    client.app.state.advisor_gateway = fake  # type: ignore[attr-defined]
    try:
        r = client.post(
            "/api/v1/advisor/chat/stream",
            headers=h,
            json={"messages": [{"role": "user", "content": "How risky?"}]},
        )
    finally:
        del client.app.state.advisor_gateway  # type: ignore[attr-defined]
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    ev = _events(r.text)
    assert [e for e, _ in ev] == ["ack", "progress", "progress", "final"]
    assert ev[1][1] == {"tool": "check_risk", "label": "Checking risk rules", "state": "start"}
    assert ev[2][1]["state"] == "done"
    final = ev[-1][1]
    assert final["conversation_id"] == ev[0][1]["conversation_id"]
    assert [b["type"] for b in final["content"]] == ["text", "risk"]
    with market() as db:  # committed by the stream's own transaction
        assert db.get(DecisionRecord, final["record_id"]) is not None


def test_stream_failure_is_reported_without_internals(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h = _investor(client, market)

    class Broken:
        def chat(self, *_: object) -> ModelReply:
            raise RuntimeError("secret internal detail")

    client.app.state.advisor_gateway = Broken()  # type: ignore[attr-defined]
    try:
        r = client.post(
            "/api/v1/advisor/chat/stream",
            headers=h,
            json={"messages": [{"role": "user", "content": "Hi"}]},
        )
    finally:
        del client.app.state.advisor_gateway  # type: ignore[attr-defined]
    ev = _events(r.text)
    assert ev[-1][0] == "error"
    assert "secret" not in r.text


def test_cancelled_turn_leaves_no_proposal_record_or_evidence(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    _investor(client, market)
    cancel = {"now": False}

    class CancelAfterProposal(FakeGateway):
        def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelReply:
            if len(self.seen) == 2:
                cancel["now"] = True  # the person pressed Stop while the proposal was prepared
            return super().chat(messages, tools)

    fake = CancelAfterProposal(
        [
            _tool("suggest_improvements", {"portfolio": "P1", "goal": "fit", "lookback": "1Y"}),
            _tool(
                "propose_change",
                {"portfolio": "P1", "alternative": "fit", "from_evidence": "E1"},
                2,
            ),
            _say("Prepared."),
        ]
    )
    store = ConversationStore()
    settings = client.app.state.settings  # type: ignore[attr-defined]
    with market() as db:
        ctx = _auth(db, "tools@example.test")
        body = svc.AdvisorIn(messages=[svc.ChatMessage(role="user", content="Fix it")])
        with pytest.raises(svc.Cancelled):
            svc.chat(db, ctx, settings, body, fake, store=store, cancelled=lambda: cancel["now"])
        db.rollback()  # what the stream endpoint does on cancel
        assert db.scalars(select(Proposal).where(Proposal.source == "copilot")).all() == []
        assert (
            db.scalars(
                select(DecisionRecord).where(DecisionRecord.type == "copilot_tool_call")
            ).all()
            == []
        )
        conv = next(iter(store._items.values()))
        assert conv.evidence == []
        assert conv.turns == []
