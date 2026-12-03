"""Investor profiling by backward chaining: asks only what it needs, explains, records."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.governance.chain import verify_chain
from tests.helpers import login, make_user

pytestmark = pytest.mark.db


def _assess(
    client: TestClient, h: dict[str, str], answers: dict[str, str], *, save: bool = False
) -> dict:
    r = client.post("/api/v1/profile/assess", headers=h, json={"answers": answers, "save": save})
    assert r.status_code == 200, r.text
    return r.json()


def test_consultation_asks_only_needed_questions(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    answers: dict[str, str] = {}
    asked: list[str] = []
    script = {
        "horizon": "gt10",
        "drop_reaction": "hold",
        "income_need": "no",
        "emergency_fund": "yes",
        "experience": "some",
    }
    for _ in range(10):
        res = _assess(client, h, answers)
        if res["status"] == "complete":
            break
        q = res["next_questions"][0]
        assert q["why"]
        assert q["options"]
        asked.append(q["id"])
        answers[q["id"]] = script[q["id"]]
    assert res["profile_class"] == "balanced"
    assert res["profile_label"] == "Balanced"
    assert "experience" not in asked  # only needed for an "invest more" answer
    assert set(asked) == {"horizon", "drop_reaction", "income_need", "emergency_fund"}
    assert "Your profile is the more careful of comfort and capacity" in res["reasons"]
    assert res["saved"] is False
    assert client.get("/api/v1/profile").json() is None


def test_single_answer_can_decide(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    res = _assess(client, h, {"drop_reaction": "sell"})
    assert res["status"] == "complete"
    assert res["profile_class"] == "conservative"


def test_conflicts_are_explained(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    res = _assess(
        client,
        h,
        {
            "drop_reaction": "buy_more",
            "experience": "experienced",
            "horizon": "lt2",
            "emergency_fund": "no",
        },
    )
    assert res["profile_class"] == "conservative"  # capacity 1 decides
    assert len(res["conflicts"]) == 2


def test_save_records_profile_and_feeds_risk_limits(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    res = _assess(
        client,
        h,
        {
            "drop_reaction": "sell_some",
            "horizon": "gt10",
            "income_need": "no",
            "emergency_fund": "yes",
        },
        save=True,
    )
    assert res["profile_class"] == "cautious"
    assert res["trace_id"]
    saved = client.get("/api/v1/profile").json()
    assert saved["profile_class"] == "cautious"
    assert saved["reasons"]
    with session_factory() as db:
        assert verify_chain(db).ok
    d = client.post(
        "/api/v1/risk/preview", headers=h, json={"holdings": [{"symbol": "CASH", "weight": 1.0}]}
    ).json()["diagnosis"]
    assert d["profile_class"] == "cautious"
    assert d["profile_is_default"] is False


def test_invalid_answers_rejected(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    r = client.post("/api/v1/profile/assess", headers=h, json={"answers": {"horizon": "tomorrow"}})
    assert r.status_code == 422
    assert client.get("/api/v1/profile/questions").json()[0]["options"]
