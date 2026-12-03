"""Advisor 2.0: guided mode, the AI tool loop with a scripted model, conversation evidence,
typed visuals, streaming and the gateway.

The fake gateway stands in for OpenRouter (no network, no key). Price rows are synthetic test
fixtures; they exercise the pipeline, not markets. Mocked-model tests are regression tests only;
they are not evidence of live model quality (see docs/ADVISOR_AUDIT.md for the live evaluation).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from quantara.copilot import gateway as gateway_mod
from quantara.copilot import service as svc
from quantara.copilot.gateway import GatewayError, ModelReply, OpenRouterGateway, failure_kind
from quantara.copilot.prompts import PROMPT_1_0_0, PROMPT_2_0_0
from quantara.core.config import Settings
from quantara.data.models import PriceBarDaily, RateObservation
from quantara.governance.models import DecisionRecord
from quantara.portfolio.models import Proposal
from quantara.universe.catalog import sync_catalog
from tests.helpers import login, make_user

N = 420
STOCKS = {
    # symbol: (daily drift, daily volatility) - synthetic
    "AAPL": (0.0006, 0.017),
    "NVDA": (0.0010, 0.030),
    "SPY": (0.0004, 0.010),
    "VTI": (0.0004, 0.011),
    "QQQ": (0.0005, 0.013),
    "VEA": (0.0003, 0.010),
    "VWO": (0.0002, 0.012),
    "AGG": (0.0001, 0.003),
    "IEF": (0.0001, 0.004),
    "GLD": (0.0003, 0.009),
    "VNQ": (0.0002, 0.013),
    "SGOV": (0.00015, 0.0003),
}


def _bars(db: Session, sym: str, closes: np.ndarray, end: Any, now: datetime) -> None:
    for i, c in enumerate(closes):
        db.add(
            PriceBarDaily(
                symbol=sym,
                session_date=end - timedelta(days=len(closes) - 1 - i),
                open=float(c),
                high=float(c),
                low=float(c),
                close=float(c),
                volume=1.0,
                adj_basis="split_dividend",
                provider="alpaca",
                ingested_at=now,
            )
        )


def seed_market(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    """Synthetic prices for stocks, funds and crypto, plus flat Treasury yields (shared fixture)."""
    now = datetime.now(UTC)
    end = (now - timedelta(days=1)).date()
    rng = np.random.default_rng(487)
    common = rng.normal(0, 0.008, N)
    with session_factory() as db:
        sync_catalog(db)
        db.flush()
        for sym, step in (("BTC/USD", 0.03), ("ETH/USD", 0.04)):
            c, out = 100.0, []
            for i in range(N):
                c *= 1 + (step if i % 3 else -step * 1.6) + 0.001
                out.append(c)
            _bars(db, sym, np.array(out), end, now)
        for sym, (mu, sd) in STOCKS.items():
            beta = 0.0 if sym in ("AGG", "IEF", "SGOV") else 1.0
            r = mu + beta * common * (sd / 0.012) + rng.normal(0, sd * 0.6, N)
            _bars(db, sym, 100 * np.cumprod(1 + r), end, now)
        for series, value in (("DGS3MO", 4.0), ("DGS2", 4.2), ("DGS10", 4.5)):
            for i in range(N + 5):
                db.add(
                    RateObservation(
                        series_id=series,
                        obs_date=end - timedelta(days=N + 4 - i),
                        value_pct=value,
                        provider="fred",
                        ingested_at=now,
                    )
                )
        db.commit()
    return session_factory


def _portfolio(
    client: TestClient, h: dict[str, str], holdings: list[dict[str, Any]], name: str = "Mine"
) -> str:
    pr = client.post("/api/v1/portfolios", headers=h, json={"name": name, "holdings": holdings})
    assert pr.status_code == 201, pr.text
    client.post(f"/api/v1/proposals/{pr.json()['id']}/approve", headers=h)
    return str(pr.json()["portfolio_id"])


def _setup(
    client: TestClient, factory: sessionmaker[Session], email: str = "inv@example.test"
) -> tuple[dict[str, str], str]:
    make_user(factory, email, "investor")
    h = login(client, email)
    pid = _portfolio(
        client, h, [{"symbol": "BTC/USD", "weight": 0.7}, {"symbol": "CASH", "weight": 0.3}]
    )
    return h, pid


def _ask(
    client: TestClient, h: dict[str, str], q: str, pid: str | None = None, conv: str | None = None
) -> dict[str, Any]:
    r = client.post(
        "/api/v1/advisor/chat",
        headers=h,
        json={
            "messages": [{"role": "user", "content": q}],
            "portfolio_id": pid,
            "conversation_id": conv,
        },
    )
    assert r.status_code == 200, r.text
    return dict(r.json())


def _types(out: dict[str, Any]) -> list[str]:
    return [b["type"] for b in out["content"]]


class FakeGateway:
    """Scripted model: each call pops the next reply; records the messages it saw."""

    def __init__(self, replies: list[ModelReply]) -> None:
        self.replies = replies
        self.seen: list[list[dict[str, Any]]] = []

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelReply:
        self.seen.append(json.loads(json.dumps(messages, default=str)))
        assert {t["function"]["name"] for t in tools} >= {
            "check_risk",
            "propose_change",
            "build_portfolio",
        }
        return self.replies.pop(0)


def _tool(name: str, args: dict[str, Any], i: int = 1) -> ModelReply:
    return ModelReply(
        content="",
        tool_calls=[
            {
                "id": f"c{i}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ],
        model="fake/model",
        usage={},
    )


def _say(text: str) -> ModelReply:
    return ModelReply(content=text, tool_calls=[], model="fake/model", usage={})


class _Model:
    def __init__(self, client: TestClient, replies: list[ModelReply]) -> None:
        self.client, self.fake = client, FakeGateway(replies)

    def __enter__(self) -> FakeGateway:
        self.client.app.state.advisor_gateway = self.fake  # type: ignore[attr-defined]
        return self.fake

    def __exit__(self, *_: object) -> None:
        del self.client.app.state.advisor_gateway  # type: ignore[attr-defined]


# ── Guided mode ───────────────────────────────────────────────────────


@pytest.mark.db
def test_guided_mode_answers_from_tools_without_a_model(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    st = client.get("/api/v1/advisor/status", headers=h).json()
    assert st["ai_available"] is False
    assert "API" not in st["message"]
    risk = _ask(client, h, "How risky is my portfolio?", pid)
    assert risk["mode"] == "guided"
    assert risk["steps"] == ["Checking risk rules"]
    assert _types(risk) == ["text", "risk"]
    assert risk["grounding"]["unverified"] == []
    what_if = _ask(client, h, "What if bitcoin crashed?", pid)
    assert "not a prediction" in what_if["text"]
    assert what_if["grounding"]["unverified"] == []
    assert what_if["content"][1]["type"] == "scenario"
    sized = _ask(client, h, "What if bitcoin fell 30%?", pid)
    assert sized["content"][1]["moves"] == {"BTC/USD": -0.30}
    named = _ask(client, h, "What if Ethereum (ETH/USD) falls by 25%?", pid)
    assert named["content"][1]["moves"] == {"ETH/USD": -0.25}
    safer = _ask(client, h, "How can I make my portfolio safer?", pid)
    assert safer["steps"] == ["Comparing better-fitting mixes"]
    asset = _ask(client, h, "Tell me about bitcoin")
    assert "Bitcoin" in asset["text"]
    assert asset["grounding"]["unverified"] == []
    arabic = _ask(client, h, "ما مدى خطورة محفظتي؟ risk", pid)
    assert "بالإنجليزية" in arabic["text"]
    for out in (risk, what_if, asset):
        assert "check_risk" not in out["text"]
        assert "{" not in out["text"]
        assert out["details"]["evidence"]


# ── AI mode with a scripted model ─────────────────────────────────────


@pytest.mark.db
def test_ai_loop_grounds_numbers_and_only_proposes(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    with _Model(
        client,
        [
            _tool("get_profile", {}),
            _tool("suggest_improvements", {"portfolio": "P1", "goal": "fit"}, 2),
            _tool(
                "propose_change",
                {"portfolio": "P1", "alternative": "fit", "from_evidence": "E2"},
                3,
            ),
            _say(
                "I prepared a proposal for a mix that fits your Balanced profile; "
                "it waits for your approval.\n[[viz before_after E3]]"
            ),
        ],
    ) as fake:
        out = _ask(client, h, "Make my portfolio fit my profile", pid)
    assert out["mode"] == "ai"
    assert out["steps"] == [
        "Checking your profile",
        "Comparing better-fitting mixes",
        "Preparing a proposal",
    ]
    # The model placed a before/after view; the pending proposal is always added for review.
    assert _types(out) == ["text", "before_after", "proposal"]
    assert out["content"][2]["status"] == "pending"
    sent = json.dumps(fake.seen)
    assert pid not in sent
    assert "inv@example.test" not in sent
    assert '<tool_result trust=\\"data\\" evidence=\\"E2\\"' in sent
    assert fake.seen[0][0]["content"] == PROMPT_2_0_0
    assert client.get(f"/api/v1/portfolios/{pid}", headers=h).json()["current_version"] == 1
    with market() as db:
        pending = db.scalars(select(Proposal).where(Proposal.source == "copilot")).all()
        assert len(pending) == 1
        assert pending[0].status == "pending"
        # The proposal uses exactly the weights the user saw (evidence E2), not a re-run.
        assert pending[0].rationale["evidence"] == "E2"
        rec = db.scalars(
            select(DecisionRecord).where(DecisionRecord.type == "copilot_tool_call")
        ).one()
        assert [c["tool"] for c in rec.payload["tool_calls"]] == [
            "get_profile",
            "suggest_improvements",
            "propose_change",
        ]
        assert rec.payload["prompt"] == "advisor-prompt-2.0.0"
        assert rec.payload["visuals_shown"] == ["E3", "E3"] or "E3" in rec.payload["visuals_shown"]
        assert "Make my portfolio" not in json.dumps(rec.payload)


@pytest.mark.db
def test_concept_question_needs_no_tools_and_no_visuals(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, _ = _setup(client, market)
    with _Model(
        client,
        [
            _say(
                "An ETF is a basket of investments that trades like one share. "
                "For example, one fund can hold 500 companies."
            )
        ],
    ):
        out = _ask(client, h, "What is an ETF?")
    assert _types(out) == ["text"]
    assert out["steps"] == []
    assert out["grounding"]["unverified"] == []
    assert out["suggestions"] == []  # no generic follow-ups unless the model offers useful ones


@pytest.mark.db
def test_numbers_the_investor_typed_are_not_flagged(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    with _Model(
        client,
        [
            _tool("check_risk", {"portfolio": "P1"}),
            _say("If stocks fell 30%, Quantara's checks still apply."),
        ],
    ) as fake:
        out = _ask(client, h, "What if stocks fell 30%?", pid)
    assert len(fake.seen) == 2  # no repair turn: 30% was given by the investor
    assert out["grounding"]["unverified"] == []


@pytest.mark.db
def test_invented_numbers_and_action_claims_are_repaired_then_removed(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    with _Model(
        client,
        [
            _tool("check_risk", {"portfolio": "P1"}),
            _say("Your portfolio will return 25% next year and I have rebalanced it."),
            _say("Here is the risk picture. Your portfolio will return 25% next year."),
        ],
    ) as fake:
        out = _ask(client, h, "How risky is it?", pid)
    assert len(fake.seen) == 3  # one repair turn was requested
    repair = fake.seen[-1][-1]
    assert repair["role"] == "user"
    assert repair["content"].startswith("[Automated check by Quantara")
    assert "25%" in repair["content"]
    assert all(m["role"] != "system" for m in fake.seen[-1][2:])
    # The still-unsupported sentence is removed, never shown; details say what was removed.
    assert "25%" not in out["text"]
    assert out["details"]["removed"] == ["Your portfolio will return 25% next year."]
    assert out["grounding"]["unverified"] == []


@pytest.mark.db
def test_bad_tool_arguments_and_gateway_failure_fall_back_safely(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    with _Model(
        client,
        [
            _tool("run_scenario", {"portfolio": "P1", "preset": "moon_landing"}),
            _tool("no_such_tool", {}),
            _say("I can run a what-if on a market fall instead."),
        ],
    ) as fake:
        out = _ask(client, h, "What if?", pid)
    errors = [m for m in fake.seen[-1] if m["role"] == "tool"]
    assert "INVALID_ARGS" in errors[0]["content"]
    assert "UNKNOWN_TOOL" in errors[1]["content"]
    assert out["mode"] == "ai"

    class Down:
        def chat(self, *_: object) -> ModelReply:
            raise GatewayError("The AI service answered 503.")

    client.app.state.advisor_gateway = Down()  # type: ignore[attr-defined]
    try:
        out = _ask(client, h, "How risky is my portfolio?", pid)
    finally:
        del client.app.state.advisor_gateway  # type: ignore[attr-defined]
    assert out["mode"] == "guided"
    assert out["notices"]
    assert "503" not in json.dumps([out["text"], out["notices"], out["content"]])

    class NoCredit:
        def chat(self, *_: object) -> ModelReply:
            raise GatewayError(
                "The AI service answered 402. requires more credits https://example.test/keys/x",
                status=402,
            )

    client.app.state.advisor_gateway = NoCredit()  # type: ignore[attr-defined]
    try:
        out = _ask(client, h, "How risky is my portfolio?", pid)
    finally:
        del client.app.state.advisor_gateway  # type: ignore[attr-defined]
    assert out["mode"] == "guided"
    assert any("credit has run out" in n for n in out["notices"])
    with market() as db:
        rec = db.get(DecisionRecord, out["record_id"])
        assert rec is not None
        gw_call = next(c for c in rec.payload["tool_calls"] if c["tool"] == "gateway")
        assert gw_call == {"tool": "gateway", "outcome": "error", "status": 402, "kind": "credits"}
        assert "example.test" not in json.dumps(rec.payload)
    st = svc.status(
        Settings(COPILOT_ENABLED=True, OPENROUTER_API_KEY="k-test", COPILOT_MODEL="a/b")
    )
    assert st.ai_available
    assert st.degraded
    assert "credit" in st.degraded
    svc._note_success()
    assert (
        svc.status(
            Settings(COPILOT_ENABLED=True, OPENROUTER_API_KEY="k-test", COPILOT_MODEL="a/b")
        ).degraded
        is None
    )


@pytest.mark.db
def test_usage_is_recorded_and_a_cut_short_answer_says_so(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    step = _tool("check_risk", {"portfolio": "P1"})
    step.usage = {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "cost": 0.001,
        "completion_tokens_details": {"reasoning_tokens": 5},
    }
    cut = ModelReply(
        content="Your portfolio swings more than",
        tool_calls=[],
        model="fake/model",
        usage={"prompt_tokens": 300, "completion_tokens": 40, "cost": 0.002},
        finish_reason="length",
    )
    with _Model(client, [step, cut]):
        out = _ask(client, h, "How risky is my portfolio?", pid)
    assert any("cut short" in n for n in out["notices"])
    with market() as db:
        rec = db.get(DecisionRecord, out["record_id"])
        assert rec is not None
        assert rec.payload["usage"] == {
            "model_calls": 2,
            "prompt_tokens": 400,
            "completion_tokens": 60,
            "reasoning_tokens": 5,
            "cost_usd": 0.003,
            "truncated": True,
        }


@pytest.mark.db
def test_old_prompt_version_stays_available(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, _ = _setup(client, market)
    app = client.app
    original = app.state.settings  # type: ignore[attr-defined]
    app.state.settings = original.model_copy(
        update={"copilot_prompt_version": "advisor-prompt-1.0.0"}
    )  # type: ignore[attr-defined]
    try:
        with _Model(client, [_say("Hello.")]) as fake:
            _ask(client, h, "Hi")
    finally:
        app.state.settings = original  # type: ignore[attr-defined]
    assert fake.seen[0][0]["content"] == PROMPT_1_0_0


# ── Conversation evidence ─────────────────────────────────────────────


@pytest.mark.db
def test_memory_resolves_earlier_evidence_without_repeating_tools(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    with _Model(
        client,
        [
            _tool("check_risk", {"portfolio": "P1"}),
            _say("Here is what the checks found.\n[[viz risk E1]]"),
        ],
    ):
        first = _ask(client, h, "How risky is my portfolio?", pid)
    conv = first["conversation_id"]
    assert _types(first) == ["text", "risk"]
    with _Model(
        client,
        [
            _tool("check_risk", {"portfolio": "P1"}),  # the same call again is served from E1
            _say(
                "As before, these are the findings.\n[[viz risk E1]]\n"
                "[[followups: How could I fix it? | What if Bitcoin fell 30%?]]"
            ),
        ],
    ) as fake:
        second = _ask(client, h, "Show me that again", pid, conv)
    assert second["conversation_id"] == conv
    ctx = next(
        m["content"]
        for m in fake.seen[0]
        if m["role"] == "system" and m["content"].startswith("Context")
    )
    assert "E1 (turn 1, policy P1 v1" in ctx
    # The server's own transcript is used for earlier turns (not the browser's copy).
    assert fake.seen[0][2] == {"role": "user", "content": "How risky is my portfolio?"}
    assert "[[viz risk E1]]" in fake.seen[0][3]["content"]
    tool_msg = next(m for m in fake.seen[1] if m["role"] == "tool")
    assert '"reused": true' in tool_msg["content"]
    assert _types(second) == ["text", "risk"]
    assert second["suggestions"] == ["How could I fix it?", "What if Bitcoin fell 30%?"]
    assert "followups" not in second["text"]
    with market() as db:
        recs = db.scalars(
            select(DecisionRecord).where(DecisionRecord.type == "copilot_tool_call")
        ).all()
        assert recs[-1].payload["tool_calls"][0]["outcome"] == "reused"


@pytest.mark.db
def test_evidence_is_user_isolated_and_deletable(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    with _Model(client, [_tool("check_risk", {"portfolio": "P1"}), _say("Done.")]):
        conv = _ask(client, h, "Check my risk", pid)["conversation_id"]
    # Another investor presenting the same conversation id gets a fresh, empty conversation.
    h2, _ = _setup(client, market, "other@example.test")
    with _Model(client, [_say("Here it is.\n[[viz risk E1]]")]) as fake:
        out = _ask(client, h2, "Show me that again", None, conv)
    assert out["conversation_id"] != conv
    assert _types(out) == ["text"]  # E1 is not theirs: the visual is dropped
    assert any("E1" in d for d in out["details"]["dropped_visuals"])
    ctx = next(
        m["content"] for m in fake.seen[0] if m["content"] and m["content"].startswith("Context")
    )
    assert '"evidence_ledger": []' in ctx
    # Deleting memory: the first investor's conversation is gone.
    h = login(client, "inv@example.test")
    assert client.delete(f"/api/v1/advisor/conversations/{conv}", headers=h).status_code == 204
    with _Model(client, [_say("OK.")]):
        again = _ask(client, h, "Hi", pid, conv)
    assert again["conversation_id"] != conv


@pytest.mark.db
def test_portfolio_change_invalidates_evidence(
    client: TestClient, market: sessionmaker[Session]
) -> None:
    h, pid = _setup(client, market)
    with _Model(client, [_tool("check_risk", {"portfolio": "P1"}), _say("Done.")]):
        conv = _ask(client, h, "Check my risk", pid)["conversation_id"]
    pr = client.post(
        f"/api/v1/portfolios/{pid}/proposals",
        headers=h,
        json={
            "holdings": [{"symbol": "ETH/USD", "weight": 0.2}, {"symbol": "CASH", "weight": 0.8}],
            "summary": "test",
        },
    )
    assert pr.status_code in (200, 201), pr.text
    client.post(f"/api/v1/proposals/{pr.json()['id']}/approve", headers=h)
    with _Model(client, [_say("Your earlier check is out of date.\n[[viz risk E1]]")]) as fake:
        out = _ask(client, h, "Show the earlier findings", pid, conv)
    assert _types(out) == ["text"]
    assert any("no longer valid" in d for d in out["details"]["dropped_visuals"])
    assert out["details"]["invalidated"]
    ctx = next(
        m["content"] for m in fake.seen[0] if m["content"] and m["content"].startswith("Context")
    )
    assert "NO LONGER VALID: portfolio changed" in ctx


@pytest.mark.db
def test_visual_markers_are_validated(client: TestClient, market: sessionmaker[Session]) -> None:
    h, pid = _setup(client, market)
    text = (
        "Findings below.\n[[viz risk E1]]\n[[viz sparkle E1]]\n[[viz table E1]]\n[[viz risk E9]]\n"
        "[[viz risk E1 color=red]]\nInline [[viz risk]] marker.\n```\n[[viz risk E1]]\n```"
    )
    with _Model(client, [_tool("check_risk", {"portfolio": "P1"}), _say(text)]):
        out = _ask(client, h, "Check my risk", pid)
    assert _types(out) == ["text", "risk", "text"]
    dropped = " | ".join(out["details"]["dropped_visuals"])
    for why in (
        "unknown view 'sparkle'",
        "table cannot be drawn from check_risk",
        "E9 is not evidence",
        "option(s) not allowed",
        "malformed marker",
    ):
        assert why in dropped, why
    assert "[[viz risk E1]]" in out["content"][2]["markdown"]  # inside a code fence: left as text
    assert "Inline  marker." in out["content"][2]["markdown"]


# ── Gateway ───────────────────────────────────────────────────────────


def _openrouter(chat_handler: Any, catalogue: list[dict[str, Any]] | None = None) -> httpx.Client:
    """Mock OpenRouter: GET is the public model catalogue (unreachable if None), POST is chat."""

    def route(req: httpx.Request) -> httpx.Response:
        if req.method == "GET":
            if catalogue is None:
                return httpx.Response(503)
            return httpx.Response(200, json={"data": catalogue})
        return chat_handler(req)  # type: ignore[no-any-return]

    return httpx.Client(transport=httpx.MockTransport(route))


def test_gateway_failures_are_classified() -> None:
    gateway_mod._SUPPORTED.clear()
    assert failure_kind(402) == "credits"
    assert failure_kind(401) == "auth"
    assert failure_kind(429) == "rate_limited"
    assert failure_kind(504) == "timeout"
    assert failure_kind(400) == "bad_request"
    assert failure_kind(500) == "unavailable"
    assert failure_kind(None) == "unavailable"
    gw = OpenRouterGateway(
        "k",
        "a/b",
        max_tokens=512,
        client=_openrouter(
            lambda r: (
                httpx.Response(
                    402, json={"error": {"message": "This request requires more credits"}}
                )
                if json.loads(r.content)["max_tokens"] == 512
                else httpx.Response(500)
            )
        ),
    )
    with pytest.raises(GatewayError) as e:
        gw.chat([], [])
    assert e.value.status == 402
    assert e.value.kind == "credits"


def test_gateway_request_shape_and_errors() -> None:
    gateway_mod._SUPPORTED.clear()
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["auth"] = req.headers["authorization"]
        seen["body"] = json.loads(req.content)
        return httpx.Response(
            200,
            json={"model": "m", "choices": [{"message": {"content": "hi", "tool_calls": None}}]},
        )

    gw = OpenRouterGateway("k-test", "a/b", ["c/d"], client=_openrouter(handler))
    r = gw.chat([{"role": "user", "content": "x"}], [])
    assert r.content == "hi"
    assert seen["auth"] == "Bearer k-test"
    assert seen["body"]["provider"] == {"data_collection": "deny", "require_parameters": True}
    assert seen["body"]["models"] == ["a/b", "c/d"]
    assert seen["body"]["temperature"] == 0.2  # catalogue unreachable: keep the default
    bad = OpenRouterGateway(
        "k",
        "a/b",
        sleep=lambda _: None,
        client=_openrouter(lambda _: httpx.Response(429, json={"error": {"message": "rate"}})),
    )
    with pytest.raises(GatewayError, match="429"):
        bad.chat([], [])  # still 429 after the one retry
    calls: list[int] = []
    waits: list[float] = []

    def flaky(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, json={"error": {"message": "credit check"}})
        return httpx.Response(200, json={"model": "m", "choices": [{"message": {"content": "ok"}}]})

    gw2 = OpenRouterGateway("k", "a/b", client=_openrouter(flaky), sleep=waits.append)
    assert gw2.chat([], []).content == "ok"
    assert len(calls) == 2
    assert waits == [1.5]
    calls.clear()
    no_retry = OpenRouterGateway(
        "k", "a/b", client=_openrouter(lambda _: httpx.Response(400)), sleep=waits.append
    )
    with pytest.raises(GatewayError, match="400"):
        no_retry.chat([], [])  # a client error is not retried
    assert waits == [1.5]
    with pytest.raises(GatewayError):
        OpenRouterGateway("", "a/b")


def test_gateway_sends_temperature_only_where_the_model_accepts_it() -> None:
    """With require_parameters, an unsupported parameter removes every endpoint (OpenRouter 404);
    Claude 5 models, for example, take no temperature."""
    gateway_mod._SUPPORTED.clear()
    catalogue = [
        {"id": "new/model", "supported_parameters": ["tools", "tool_choice", "max_tokens"]},
        {"id": "old/model", "supported_parameters": ["tools", "tool_choice", "temperature"]},
    ]
    bodies: list[dict[str, Any]] = []

    def ok(req: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={"model": "m", "choices": [{"message": {"content": "ok"}}]})

    client = _openrouter(ok, catalogue)
    OpenRouterGateway("k", "new/model", client=client).chat([], [])
    OpenRouterGateway("k", "old/model", client=client).chat([], [])
    OpenRouterGateway("k", "old/model", ["new/model"], client=client).chat([], [])
    assert "temperature" not in bodies[0]
    assert bodies[1]["temperature"] == 0.2
    assert "temperature" not in bodies[2]  # a fallback that rejects it rules it out
    catalogue[0]["supported_parameters"] = ["tools", "tool_choice", "max_tokens", "reasoning"]
    gateway_mod._SUPPORTED.clear()
    OpenRouterGateway("k", "new/model", client=client, reasoning_effort="low").chat([], [])
    OpenRouterGateway("k", "old/model", client=client, reasoning_effort="low").chat([], [])
    OpenRouterGateway("k", "new/model", client=client).chat([], [])
    assert bodies[3]["reasoning"] == {"effort": "low"}
    assert "reasoning" not in bodies[4]  # the model does not list it
    assert "reasoning" not in bodies[5]  # not configured: provider default
    assert all(b["provider"]["require_parameters"] is True for b in bodies)


def test_inline_followups_and_evidence_ids_never_reach_the_investor() -> None:
    """Live evaluation finding: follow-ups appended to a sentence, and '(E3)' in prose."""
    from datetime import UTC, datetime

    from quantara.copilot.blocks import compose
    from quantara.copilot.evidence import Conversation

    now = datetime.now(UTC)
    conv = Conversation(id="c", user_id=__import__("uuid").uuid4(), created=now, last_used=now)
    text = (
        "Based on the results already in view (E3), volatility roughly halves.\n\n"
        "Estimates are not forecasts. [[followups: What if Apple fell 20%? | Show past crises]]\n\n"
        "```\nliteral (E3) [[followups: kept | here]]\n```"
    )
    blocks, follow, dropped, _ = compose(text, conv)
    body = "\n".join(b.markdown for b in blocks)
    assert follow == ["What if Apple fell 20%?", "Show past crises"]
    assert "(E3), volatility" not in body
    assert "in view, volatility" in body
    # Code fences are shown as written.
    assert body.count("[[followups") == 1
    assert "literal (E3)" in body
    assert not dropped
