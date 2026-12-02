"""What the model is asked to return. Anything that does not fit is rejected before it reaches the rest of the code."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import OutputProblem

Field4 = Literal["problem", "uncertainty", "novelty", "approach"]


class _Loose(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Quote(_Loose):
    field: Field4
    text: str = Field(min_length=1, max_length=600)


class JudgedCriterion(_Loose):
    id: Literal["new_knowledge", "uncertainty", "systematic"]
    status: Literal["covered", "weak", "missing"]
    quotes: list[Quote] = []
    reason: str = Field(default="", max_length=600)


class JudgeOut(_Loose):
    criteria: list[JudgedCriterion]
    routine_signals: list[Quote] = []
    verdict: Literal["likely_rd", "borderline", "unlikely", "needs_info"]
    headline: str = Field(min_length=3, max_length=400)
    questions: list[str] = Field(default=[], max_length=12)


class CriticPoint(_Loose):
    section: Literal["summary", "uncertainty", "activities"]
    severity: Literal["major", "minor"]
    quote: str = Field(min_length=1, max_length=600)
    comment: str = Field(min_length=1, max_length=800)


class CriticOut(_Loose):
    overall: str = Field(default="", max_length=800)
    points: list[CriticPoint] = Field(default=[], max_length=20)


class WriterActivities(_Loose):
    intro: str = Field(default="", max_length=600)
    bullets: list[str] = Field(default=[], max_length=20)


class WriterOut(_Loose):
    summary: str = Field(min_length=1, max_length=8000)
    uncertainty: str = Field(min_length=1, max_length=8000)
    activities: WriterActivities


class TranslatedItem(_Loose):
    id: str
    de: str = Field(min_length=1, max_length=8000)


class TranslateOut(_Loose):
    items: list[TranslatedItem]


class BackItem(_Loose):
    id: str
    en: str = Field(min_length=1, max_length=8000)


class BackOut(_Loose):
    items: list[BackItem]


def parse(model, data: dict):
    """Validates a reply against a schema. A mismatch becomes a readable problem the model can fix on retry."""
    try:
        return model.model_validate(data)
    except ValidationError as err:
        reasons = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in err.errors()[:5]]
        raise OutputProblem("The reply did not match the required shape: " + "; ".join(reasons))
