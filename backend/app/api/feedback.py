import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import get_session
from ..storage import repo
from .enquiries import _guard

router = APIRouter(prefix="/api", tags=["feedback"])
Target = Literal["question", "reviewer_point", "verdict", "rewrite", "translation"]


class MarkBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    target: Target
    ref: str = Field(min_length=1, max_length=60, pattern=r"^[A-Za-z0-9_.\-]+$")
    useful: Optional[bool] = None            # null takes the mark back


class Votes(BaseModel):
    votes: dict[str, bool]


class Summary(BaseModel):
    targets: dict[str, dict[str, int]]
    total: int


@router.put("/enquiries/{enquiry_id}/feedback", response_model=Votes)
def mark(enquiry_id: int, body: MarkBody, session: Session = Depends(get_session)):
    """Marks one AI suggestion as useful or not. The marks feed the Evals page."""
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    _guard(lambda: repo.set_feedback(session, enquiry, body.version, body.target, body.ref, body.useful))
    return Votes(votes=repo.feedback_for(session, enquiry.id, body.version))


@router.get("/enquiries/{enquiry_id}/feedback", response_model=Votes)
def marks(enquiry_id: int, version: Optional[int] = Query(default=None, ge=1), session: Session = Depends(get_session)):
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    number = version or repo.latest(enquiry).version
    return Votes(votes=repo.feedback_for(session, enquiry.id, number))


@router.get("/feedback/summary", response_model=Summary)
def summary(session: Session = Depends(get_session)):
    """How many AI suggestions consultants marked useful and not useful, by kind."""
    targets = repo.feedback_summary(session)
    return Summary(targets=targets, total=sum(v["useful"] + v["not_useful"] for v in targets.values()))
