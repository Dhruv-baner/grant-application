import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..ai import budget
from ..ai.errors import AIError
from ..db import get_session
from ..intake import Intake
from ..research import agent
from ..research.models import Decision, Finding, Flag
from ..research.parse import flags_for
from ..storage import repo
from ..storage.models import ResearchExample
from .ai import _ai_http
from .enquiries import _guard, iso

router = APIRouter(prefix="/api", tags=["research"])
EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "research"
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


class FindingOut(Finding):
    index: int
    decision: Decision = "undecided"


class ResearchOut(BaseModel):
    id: int
    created_at: str
    company: str
    website: Optional[str]
    model: str
    searches: int
    queries: list[str]
    findings: list[FindingOut]
    flags: list[Flag]
    errors: list[str]
    dropped: int
    cached: bool
    saved_as: Optional[str]


def build_out(session: Session, enquiry, row) -> ResearchOut:
    p = row.payload
    decisions = repo.research_decisions(session, row.id)
    findings = [FindingOut(**f, index=i, decision=decisions.get(i, "undecided")) for i, f in enumerate(p["findings"])]
    intake = Intake.model_validate(repo.latest(enquiry).intake)
    live = [Finding(**f.model_dump(exclude={"index", "decision"})) for f in findings if f.decision != "rejected"]
    return ResearchOut(id=row.id, created_at=iso(row.created_at), company=p["company"], website=p.get("website"), model=p["model"],
                       searches=p["searches"], queries=p["queries"], findings=findings,
                       flags=flags_for(intake.employees, intake.registered_in_germany, live), errors=p["errors"],
                       dropped=p["dropped"], cached=p.get("cached", False), saved_as=p.get("saved_as"))


class RunBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    website: Optional[str] = None


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: int
    decision: Decision


class NameBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


def _slug(name: str) -> str:
    if not SLUG.match(name or ""):
        raise HTTPException(422, "Use 1 to 40 lowercase letters, digits or hyphens for the name.")
    return name


@router.post("/enquiries/{enquiry_id}/research", response_model=ResearchOut)
def run_research(enquiry_id: int, body: RunBody, session: Session = Depends(get_session),
                 researcher: Optional[agent.Researcher] = Depends(agent.get_researcher)):
    """One bounded web search run for the company. The findings are suggestions: the consultant accepts or rejects each."""
    try:
        researcher = agent.require_researcher(researcher)
    except AIError as err:
        raise _ai_http(err)
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    try:
        website = agent.check_website(body.website)
    except ValueError as err:
        raise HTTPException(422, str(err))
    try:
        budget.check(session, budget.RESEARCH_UNITS)
    except AIError as err:
        raise _ai_http(err)
    try:
        try:
            payload = agent.run(researcher, enquiry.company_name, website)
        finally:
            budget.record(session, budget.RESEARCH_UNITS)
    except AIError as err:
        raise _ai_http(err)
    return build_out(session, enquiry, repo.save_research_run(session, enquiry, payload))


@router.get("/enquiries/{enquiry_id}/research", response_model=Optional[ResearchOut])
def latest_research(enquiry_id: int, session: Session = Depends(get_session)):
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    row = repo.latest_research_run(session, enquiry.id)
    return build_out(session, enquiry, row) if row else None


@router.put("/enquiries/{enquiry_id}/research/{run_id}/decision", response_model=ResearchOut)
def decide(enquiry_id: int, run_id: int, body: DecisionBody, session: Session = Depends(get_session)):
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    run = _guard(lambda: repo.get_research_run(session, enquiry.id, run_id))
    _guard(lambda: repo.set_research_decision(session, enquiry, run, body.index, body.decision))
    return build_out(session, enquiry, run)


@router.get("/research/examples", response_model=list[str])
def examples(session: Session = Depends(get_session)) -> list[str]:
    """Saved real runs that can be replayed offline: ones saved here, and any shipped with the code."""
    saved = {r.name for r in session.query(ResearchExample.name)}
    shipped = {p.stem for p in EXAMPLES_DIR.glob("*.json")} if EXAMPLES_DIR.exists() else set()
    return sorted(saved | shipped)


@router.post("/enquiries/{enquiry_id}/research/save-example", response_model=dict)
def save_example(enquiry_id: int, body: NameBody, session: Session = Depends(get_session)):
    """Keeps the latest run as a replayable example, in the database. Only worth doing with a real run on a real company."""
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    row = repo.latest_research_run(session, enquiry.id)
    if not row:
        raise HTTPException(409, "There is no research run to save yet.")
    if row.payload.get("cached"):
        raise HTTPException(409, "That run is itself a replay, so there is nothing new to save.")
    name = _slug(body.name)
    doc = {**row.payload, "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cached": True, "saved_as": name}
    existing = session.get(ResearchExample, name)
    if existing:
        existing.payload, existing.saved_at = doc, datetime.now(timezone.utc)
    else:
        session.add(ResearchExample(name=name, payload=doc))
    session.commit()
    return {"saved": name}


@router.post("/enquiries/{enquiry_id}/research/replay", response_model=ResearchOut)
def replay(enquiry_id: int, body: NameBody, session: Session = Depends(get_session)):
    """Loads a saved run. It is labelled as a replay everywhere, because it was not made for this company."""
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    name = _slug(body.name)
    saved = session.get(ResearchExample, name)
    if saved:
        payload = dict(saved.payload)
    else:
        path = EXAMPLES_DIR / f"{name}.json"
        if not path.exists():
            raise HTTPException(404, f"There is no saved example called '{body.name}'.")
        payload = json.loads(path.read_text(encoding="utf-8"))
    payload.update({"cached": True, "saved_as": name})
    return build_out(session, enquiry, repo.save_research_run(session, enquiry, payload, action="research_replay"))
