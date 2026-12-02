"""Shapes for the R&D check.

The result shape is shared: the rule-based screen fills it in today and the AI judge fills in the
same shape later (source = "ai"). The UI reads this shape and does not care who produced it.
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

FieldName = Literal["problem", "uncertainty", "novelty", "approach"]
Verdict = Literal["likely_rd", "borderline", "unlikely", "needs_info", "not_eligible"]


class EligibilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    registered_in_germany: Optional[bool] = None
    problem: str = Field(default="", max_length=5000)
    uncertainty: str = Field(default="", max_length=5000)
    novelty: str = Field(default="", max_length=5000)
    approach: str = Field(default="", max_length=5000)


class Evidence(BaseModel):
    signal_id: str
    field: FieldName
    phrase: str          # the words that matched, as the client wrote them
    sentence: str        # the sentence they sit in
    negated: bool = False


class CriterionResult(BaseModel):
    id: str
    label: str
    status: Literal["covered", "weak", "missing"]
    score: float
    evidence: list[Evidence]
    question: Optional[str] = None   # what to ask the client when not fully covered


class GateResult(BaseModel):
    germany: Literal["pass", "fail", "unknown"]
    message: str


class EligibilityResult(BaseModel):
    source: Literal["rules", "ai"]
    verdict: Verdict
    headline: str
    gate: GateResult
    criteria: list[CriterionResult]
    routine_signals: list[Evidence]
    routine_score: float
    negated: list[Evidence]          # matches ignored because the sentence negates them
    requires_confirmation: bool      # the consultant must confirm before drafting
    caveat: str
    config_version: str
