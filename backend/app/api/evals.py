import json
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..ai import budget
from ..ai.client import LLM, get_llm, require_llm
from ..ai.errors import AIError
from ..config import get_settings
from ..db import get_session
from ..evals import cases as case_files
from ..evals.runner import evaluate, run_default
from ..storage import repo
from .ai import _ai_http, _guard_ai

router = APIRouter(prefix="/api", tags=["evals"])
COOLDOWN_SECONDS = 300            # a second press within this time shows the saved run instead of spending the day's AI calls again


@router.get("/evals/report")
def get_report() -> Optional[dict]:
    """The saved rules-only report on every labelled case (made by `make evals`), or null."""
    path = case_files.REPORT_PATH
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@router.post("/evals/run")
def run_rules_now() -> dict:
    """Runs the rules-only evaluation now. It is free and takes a moment. Nothing is saved and the AI is not used."""
    return run_default()


class SavedRun(BaseModel):
    scope: str
    model: str
    created_at: datetime
    report: dict


class RunBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Literal["frozen", "all"] = "frozen"


def _out(row) -> SavedRun:
    return SavedRun(scope=row.scope, model=row.model, created_at=row.created_at, report=row.payload)


@router.get("/evals/ai-report", response_model=Optional[SavedRun])
def get_ai_report(session: Session = Depends(get_session)):
    """The last measurement of the AI on the labelled cases, or null if it has not been run here."""
    row = repo.latest_eval_run(session)
    return _out(row) if row else None


@router.post("/evals/run-ai", response_model=SavedRun)
def run_ai(body: RunBody = RunBody(), session: Session = Depends(get_session), llm: Optional[LLM] = Depends(get_llm)):
    """Measures the AI judge on the labelled cases: one call per case. The 'frozen' scope is the 30 cases nothing was tuned on."""
    llm = _guard_ai(lambda: require_llm(llm))
    last = repo.latest_eval_run(session)
    if last:
        age = (datetime.now(timezone.utc) - last.created_at.replace(tzinfo=last.created_at.tzinfo or timezone.utc)).total_seconds()
        if age < COOLDOWN_SECONDS:
            wait = int((COOLDOWN_SECONDS - age) // 60) + 1
            ago = "less than a minute ago" if age < 60 else f"{int(age // 60)} minute{'s' if age >= 120 else ''} ago"
            raise HTTPException(429, {"code": "eval_cooldown", "reasons": [], "message":
                f"The AI was measured {ago}, and that run is shown on this page. "
                f"You can run it again in about {wait} minute{'s' if wait != 1 else ''}."})
    label, cases = case_files.load_cases()
    chosen = [c for c in cases if body.scope == "all" or c.split == "frozen"]
    _guard_ai(lambda: budget.check(session, len(chosen)))
    counted = budget.CountingLLM(llm)
    model = get_settings().model_for("judge")
    try:
        report = evaluate(chosen, label, counted, [model], workers=6, extras=False)
    except AIError as err:
        raise _ai_http(err)
    finally:
        budget.record(session, counted.calls)
    report["scope"] = body.scope
    return _out(repo.save_eval_run(session, body.scope, model, report))
