import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from ..intake import Intake

CASES_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "evals" / "cases.json"
REPORT_PATH = CASES_PATH.with_name("report.json")
Truth = Literal["likely_rd", "borderline", "unlikely", "needs_info"]


class CaseRequest(BaseModel):
    problem: str = ""
    uncertainty: str = ""
    novelty: str = ""
    approach: str = ""


class Case(BaseModel):
    id: str
    category: str
    language: Literal["en", "de"]
    truth: Truth
    why: str
    request: CaseRequest
    # "test" cases were set aside early but their results were seen. "round1" cases were frozen once, run once, and are now seen too,
    # so they count as development. Only "frozen" cases (a fresh set, written before the AI judge's instructions were improved) are
    # a fair test: nothing (rules, prompts, thresholds) may be tuned by looking at them.
    split: Literal["dev", "frozen"] = "dev"


def load_cases(path: Path | None = None) -> tuple[str, list[Case]]:
    data = json.loads((path or CASES_PATH).read_text(encoding="utf-8"))
    cases = [Case.model_validate(c) for c in data["cases"]]
    ids = [c.id for c in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("Case ids must be unique.")
    return data["label_source"], cases


def case_intake(case: Case) -> Intake:
    """A made-up company around the case's text, so the same case can run through the whole tool."""
    return Intake.model_validate({
        "company_name": f"Eval case {case.id} GmbH", "company_description": "Evaluation case.", "employees": 50,
        "annual_revenue": "5000000", "registered_in_germany": True, **case.request.model_dump(),
        "project_start_year": 2026, "years": [{"year": 2026, "personnel": "100000"}]})
