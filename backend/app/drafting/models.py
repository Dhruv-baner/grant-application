"""The draft as structured data. The UI, the PDF and the Word export all read this one object."""
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RatingLevel = Literal["strong", "needs_review", "weak"]
NoteSeverity = Literal["warning", "check", "info"]
EDITABLE_SECTIONS = ("summary", "uncertainty", "activities")


class Rating(BaseModel):
    level: RatingLevel
    reason: str


class DraftSection(BaseModel):
    id: str
    heading: str
    text: str = ""
    bullets: list[str] = []
    rating: Rating
    placeholders: list[str] = []     # "[Consultant to confirm: ...]" items still open in this section
    edited: bool = False


class CostLine(BaseModel):
    year: int
    personnel: Decimal
    contractors: Decimal
    contractors_eligible: Decimal
    depreciation: Decimal
    eligible: Decimal
    credit: Decimal
    cap_applied: bool


class CostSection(BaseModel):
    id: str = "costs"
    heading: str = "Estimated eligible costs and indicative tax credit"
    text: str
    lines: list[CostLine]
    total_eligible: Decimal
    total_credit: Decimal
    rate: Decimal
    rating: Rating


class Note(BaseModel):
    severity: NoteSeverity
    text: str
    origin: Literal["cost_engine", "eligibility", "template", "ai"]


class Draft(BaseModel):
    source: Literal["template", "ai", "consultant"]
    language: Literal["en", "de"] = "en"
    title: str
    title_is_placeholder: bool
    sections: list[DraftSection]
    costs: CostSection
    notes: list[Note]
    back_translation: dict[str, str] = {}      # German drafts only: a literal English reading, per section, for checking

    def all_ratings(self) -> list[RatingLevel]:
        return [s.rating.level for s in self.sections] + [self.costs.rating.level]

    def worst_rating(self) -> RatingLevel:
        order = {"weak": 0, "needs_review": 1, "strong": 2}
        return min(self.all_ratings(), key=lambda lvl: order[lvl])


class SectionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Optional[str] = Field(default=None, max_length=8000)
    bullets: Optional[list[str]] = Field(default=None, max_length=30)


class DraftEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    sections: dict[str, SectionEdit] = {}
