"""Investor profile: questionnaire driven by the profiling rule base."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from quantara.api.deps import AUTHENTICATED, Authenticated, DbSession
from quantara.portfolio.profiling import (
    ProfileAssessment,
    Question,
    SavedProfile,
    assess,
    questions,
    saved_profile,
)

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


class AssessIn(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict, max_length=20)
    save: bool = False


@router.get("", response_model=SavedProfile | None, dependencies=[Depends(AUTHENTICATED)])
def get_profile(db: DbSession, ctx: Authenticated) -> SavedProfile | None:
    return saved_profile(db, ctx.user_id)


@router.get("/questions", response_model=list[Question], dependencies=[Depends(AUTHENTICATED)])
def get_questions() -> list[Question]:
    return questions()


@router.post("/assess", response_model=ProfileAssessment, dependencies=[Depends(AUTHENTICATED)])
def post_assess(db: DbSession, ctx: Authenticated, body: AssessIn) -> ProfileAssessment:
    """Returns the next questions the rules need, or the profile once it can be proved.
    With ``save`` the completed profile is stored and recorded in the decision log."""
    return assess(db, ctx, body.answers, save=body.save)
