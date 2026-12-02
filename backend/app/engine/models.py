"""Input and output shapes for the cost engine.

Money is Decimal inside the engine and a string over the API, so no float ever touches a tax figure.
"""
from decimal import Decimal
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Money = Annotated[Decimal, Field(ge=0, le=Decimal("999999999999"), max_digits=15, decimal_places=2)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompanyInput(_Strict):
    employees: int = Field(ge=1, le=10_000_000)
    annual_revenue: Money


class YearCosts(_Strict):
    year: int = Field(ge=1990, le=2100)
    personnel: Money
    contractors: Money = Decimal("0")
    depreciation: Money = Decimal("0")


class CalcRequest(_Strict):
    company: CompanyInput
    years: list[YearCosts] = Field(min_length=1, max_length=5)
    project_start_year: Optional[int] = Field(default=None, ge=1990, le=2100)
    team_headcount: Optional[int] = Field(default=None, ge=1, le=100_000)
    time_share_percent: Optional[Decimal] = Field(default=None, gt=0, le=100, max_digits=6, decimal_places=2)


class Flag(BaseModel):
    code: str
    severity: Literal["info", "check"]
    message: str
    year: Optional[int] = None


class YearResult(BaseModel):
    year: int
    personnel: Decimal
    contractors: Decimal
    contractors_eligible: Decimal
    depreciation: Decimal
    eligible_before_cap: Decimal
    eligible: Decimal
    cap_applied: bool
    credit: Decimal


class CalcResult(BaseModel):
    rules_version: str
    is_sme: bool
    sme_reason: str
    rate: Decimal
    years: list[YearResult]
    total_eligible: Decimal
    total_credit: Decimal
    flags: list[Flag]
