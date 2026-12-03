import json
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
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


Scope = Literal["frozen", "development", "all"]
# Stored as short codes. The column was created 10 characters wide on databases that are already deployed, and "development" is 11.
CODE = {"frozen": "frozen", "development": "dev", "all": "all"}
NAME = {v: k for k, v in CODE.items()}


class RunBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Scope = "frozen"


class RunSummary(BaseModel):
    id: int
    scope: str
    model: str
    prompt_version: str
    created_at: datetime
    groups: dict[str, dict]


def _summary(row) -> RunSummary:
    ai = (row.payload.get("splits") or {}).get("ai") or {}
    return RunSummary(id=row.id, scope=NAME.get(row.scope, row.scope), model=row.model, prompt_version=str(row.payload.get("prompt_version", "")), created_at=row.created_at,
                      groups={g: {"n": s["n"], "right": s["correct"], "costly": s["false_green"] + s["false_red"]} for g, s in ai.items() if s["n"]})


def _out(row) -> SavedRun:
    return SavedRun(scope=NAME.get(row.scope, row.scope), model=row.model, created_at=row.created_at, report=row.payload)


@router.get("/evals/ai-report", response_model=Optional[SavedRun])
def get_ai_report(covers: Optional[Literal["frozen", "development"]] = Query(default=None), session: Session = Depends(get_session)):
    """The last measurement of the AI, or null if it has not been run here. `covers` asks for the last one that included the frozen
    or the development cases."""
    row = repo.latest_eval_run(session, covers=covers)
    return _out(row) if row else None


@router.get("/evals/runs", response_model=list[RunSummary])
def list_runs(session: Session = Depends(get_session)):
    """Every measurement of the AI so far, newest first, so the number of attempts on each group of cases is visible."""
    return [_summary(r) for r in repo.list_eval_runs(session)]


@router.post("/evals/run-ai", response_model=SavedRun)
def run_ai(body: RunBody = RunBody(), session: Session = Depends(get_session), llm: Optional[LLM] = Depends(get_llm)):
    """Measures the AI judge on the labelled cases: one call per case. 'frozen' is the test cases nothing was tuned on, 'development'
    is the cases that were used while building, and 'all' is both."""
    llm = _guard_ai(lambda: require_llm(llm))
    last = repo.latest_eval_run(session, scope=CODE[body.scope])
    if last:
        age = (datetime.now(timezone.utc) - last.created_at.replace(tzinfo=last.created_at.tzinfo or timezone.utc)).total_seconds()
        if age < COOLDOWN_SECONDS:
            wait = int((COOLDOWN_SECONDS - age) // 60) + 1
            ago = "less than a minute ago" if age < 60 else f"{int(age // 60)} minute{'s' if age >= 120 else ''} ago"
            raise HTTPException(429, {"code": "eval_cooldown", "reasons": [], "message":
                f"The AI was measured {ago}, and that run is shown on this page. "
                f"You can run it again in about {wait} minute{'s' if wait != 1 else ''}."})
    label, cases = case_files.load_cases()
    chosen = [c for c in cases if body.scope == "all" or (c.split == "frozen") == (body.scope == "frozen")]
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
    return _out(repo.save_eval_run(session, CODE[body.scope], model, report))
