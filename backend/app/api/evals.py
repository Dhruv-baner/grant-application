import json
from typing import Optional

from fastapi import APIRouter

from ..evals import cases as case_files
from ..evals.runner import run_default

router = APIRouter(prefix="/api", tags=["evals"])


@router.get("/evals/report")
def get_report() -> Optional[dict]:
    """The last saved evaluation report (made by `make evals` or `make evals-ai`), or null."""
    path = case_files.REPORT_PATH
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@router.post("/evals/run")
def run_rules_now() -> dict:
    """Runs the rules-only evaluation now. It is free and takes a moment. Nothing is saved and the AI is not used."""
    return run_default()
