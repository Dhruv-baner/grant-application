"""The intake form, as the API receives it. One shape feeds the cost engine, the R&D check and the draft."""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .eligibility import EligibilityRequest
from .engine.models import CalcRequest, CompanyInput, Money, YearCosts

_TEXT_FIELDS = ("company_name", "company_description", "project_title", "problem", "uncertainty", "novelty", "approach")


class Intake(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=1, max_length=200)
    company_description: str = Field(default="", max_length=2000)
    employees: int = Field(ge=1, le=10_000_000)
    annual_revenue: Money
    registered_in_germany: Optional[bool] = None

    project_title: Optional[str] = Field(default=None, max_length=200)
    problem: str = Field(default="", max_length=5000)
    uncertainty: str = Field(default="", max_length=5000)
    novelty: str = Field(default="", max_length=5000)
    approach: str = Field(default="", max_length=5000)
    project_start_year: Optional[int] = Field(default=None, ge=1990, le=2100)

    team_headcount: Optional[int] = Field(default=None, ge=1, le=100_000)
    time_share_percent: Optional[float] = Field(default=None, gt=0, le=100)

    years: list[YearCosts] = Field(min_length=1, max_length=5)

    @field_validator(*_TEXT_FIELDS, mode="before")
    @classmethod
    def clean_text(cls, v):
        if isinstance(v, str):
            return v.replace("\x00", "").strip()
        return v

    @field_validator("company_name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v:
            raise ValueError("company name cannot be blank")
        return v

    @field_validator("project_title")
    @classmethod
    def blank_title_is_none(cls, v):
        return v or None

    def to_calc_request(self) -> CalcRequest:
        return CalcRequest(
            company=CompanyInput(employees=self.employees, annual_revenue=self.annual_revenue),
            years=self.years, project_start_year=self.project_start_year,
            team_headcount=self.team_headcount,
            time_share_percent=None if self.time_share_percent is None else f"{self.time_share_percent:g}",
        )

    def to_eligibility_request(self) -> EligibilityRequest:
        return EligibilityRequest(
            registered_in_germany=self.registered_in_germany, problem=self.problem,
            uncertainty=self.uncertainty, novelty=self.novelty, approach=self.approach)
