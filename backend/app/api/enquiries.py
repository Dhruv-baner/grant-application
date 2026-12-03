import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_session
from ..drafting.models import Draft, DraftEdit
from ..eligibility import EligibilityResult
from ..engine import CalcResult
from ..intake import Intake
from ..storage import repo
from ..storage.models import DraftVersion, Enquiry
from .calculate import get_current_year

router = APIRouter(prefix="/api", tags=["enquiries"])
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "intakes"


# --- response shapes ---------------------------------------------------------------------------

def iso(dt: datetime) -> str:
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


class EnquirySummary(BaseModel):
    id: int
    company_name: str
    status: str
    version: int
    updated_at: str
    verdict: str
    total_credit: str
    worst_rating: str
    checked_by_ai: bool = False
    placeholders: int = 0       # [Consultant to confirm: ...] items still open, including a missing title
    warnings: int = 0
    checks: int = 0
    scratch: bool = False       # an unsaved demo copy


class EnquiryDetail(BaseModel):
    id: int
    status: str
    created_at: str
    updated_at: str
    version: int
    source: str
    intake: Intake
    draft: Draft
    cost: CalcResult
    eligibility: EligibilityResult
    scratch: bool = False       # an unsaved demo copy: the page offers Save and Discard


class VersionInfo(BaseModel):
    version: int
    source: str
    note: Optional[str]
    created_at: str


class AuditOut(BaseModel):
    at: str
    actor: str
    action: str
    detail: dict


def _summary(e: Enquiry, session: Session, scratch: bool = False) -> EnquirySummary:
    v = repo.latest(e)
    review = repo.latest_ai_review(session, e.id, v.version)
    final = review.payload["final"] if review else None
    checked = bool(final and final["basis"] in ("confirmed", "ai_override"))
    draft = Draft.model_validate(v.draft)
    return EnquirySummary(
        id=e.id, company_name=e.company_name, status=e.status, version=v.version, updated_at=iso(e.updated_at),
        verdict=final["final"]["verdict"] if final else v.eligibility_result["verdict"],
        total_credit=v.cost_result["total_credit"], worst_rating=draft.worst_rating(),
        checked_by_ai=checked,
        placeholders=sum(len(sec.placeholders) for sec in draft.sections) + (1 if draft.title_is_placeholder else 0),
        warnings=sum(n.severity == "warning" for n in draft.notes), checks=sum(n.severity == "check" for n in draft.notes),
        scratch=scratch)


def _detail(e: Enquiry, v: Optional[DraftVersion] = None, session: Optional[Session] = None) -> EnquiryDetail:
    v = v or repo.latest(e)
    return EnquiryDetail(
        scratch=bool(session and repo.is_scratch(session, e.id)),
        id=e.id, status=e.status, created_at=iso(e.created_at), updated_at=iso(e.updated_at), version=v.version,
        source=v.source, intake=Intake.model_validate(v.intake), draft=Draft.model_validate(v.draft),
        cost=CalcResult.model_validate(v.cost_result), eligibility=EligibilityResult.model_validate(v.eligibility_result))


class CreateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intake: Intake
    confirm_low_eligibility: bool = False
    scratch: bool = False       # make it an unsaved demo copy, which needs a browser id


_BROWSER_ID = re.compile(r"^[A-Za-z0-9_-]{16,40}$")


def browser_id(x_scratch_owner: Optional[str] = Header(default=None)) -> Optional[str]:
    """The random id each browser keeps for itself. Not a login: it only decides whose unsaved demo copies show in the queue."""
    return x_scratch_owner if x_scratch_owner and _BROWSER_ID.match(x_scratch_owner) else None


class StatusBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["drafted", "reviewed", "sent"]


def _guard(fn):
    """Turns the repository's plain errors into HTTP errors with readable messages."""
    try:
        return fn()
    except repo.NotFound as err:
        raise HTTPException(404, str(err))
    except repo.BadInput as err:
        raise HTTPException(422, str(err))
    except repo.Conflict as err:
        raise HTTPException(409, str(err))
    except repo.ConfirmationRequired as err:
        raise HTTPException(409, {
            "code": "confirmation_required",
            "message": "The R&D check found this unlikely to qualify. Confirm to create the draft anyway.",
            "eligibility": err.eligibility.model_dump(mode="json")})


# --- routes ------------------------------------------------------------------------------------

@router.post("/enquiries", response_model=EnquiryDetail, status_code=201)
def create_enquiry(body: CreateBody, session: Session = Depends(get_session), year: int = Depends(get_current_year),
                   owner: Optional[str] = Depends(browser_id)):
    if body.scratch and not owner:
        raise HTTPException(422, "A demo copy needs a browser id. Reload the page and try again.")
    e = _guard(lambda: repo.create(session, body.intake, year, body.confirm_low_eligibility, scratch_owner=owner if body.scratch else None))
    return _detail(e, session=session)


@router.get("/enquiries", response_model=list[EnquirySummary])
def list_enquiries(session: Session = Depends(get_session), owner: Optional[str] = Depends(browser_id)):
    """Every saved enquiry, and this browser's own unsaved demo copies. Old demo copies are removed first."""
    rows = repo.list_visible(session, owner, get_settings().scratch_ttl_hours)
    scratch = repo.scratch_owners(session)
    return [_summary(e, session, scratch=e.id in scratch) for e in rows]


@router.post("/enquiries/{enquiry_id}/save", response_model=EnquiryDetail)
def save_enquiry(enquiry_id: int, session: Session = Depends(get_session)):
    """Keeps an unsaved demo copy in the queue for good. Saving an enquiry that is already saved changes nothing."""
    e = _guard(lambda: repo.get(session, enquiry_id))
    repo.save_scratch(session, e)
    return _detail(e, session=session)


@router.delete("/enquiries/{enquiry_id}")
def discard_enquiry(enquiry_id: int, session: Session = Depends(get_session)):
    """Throws an unsaved demo copy away, with everything that belongs to it. A saved enquiry cannot be deleted: it keeps its history."""
    e = _guard(lambda: repo.get(session, enquiry_id))
    counts = _guard(lambda: repo.discard_scratch(session, e))
    return {"discarded": enquiry_id, "removed": counts}


@router.get("/enquiries/{enquiry_id}", response_model=EnquiryDetail)
def get_enquiry(enquiry_id: int, session: Session = Depends(get_session)):
    return _detail(_guard(lambda: repo.get(session, enquiry_id)), session=session)


@router.put("/enquiries/{enquiry_id}/intake", response_model=EnquiryDetail)
def update_intake(enquiry_id: int, body: CreateBody, session: Session = Depends(get_session),
                  year: int = Depends(get_current_year)):
    _guard(lambda: repo.update_intake(session, enquiry_id, body.intake, year, body.confirm_low_eligibility))
    return _detail(repo.get(session, enquiry_id), session=session)


@router.put("/enquiries/{enquiry_id}/draft", response_model=EnquiryDetail)
def edit_draft(enquiry_id: int, body: DraftEdit, session: Session = Depends(get_session)):
    _guard(lambda: repo.edit_draft(session, enquiry_id, body))
    return _detail(repo.get(session, enquiry_id), session=session)


@router.patch("/enquiries/{enquiry_id}/status", response_model=EnquiryDetail)
def change_status(enquiry_id: int, body: StatusBody, session: Session = Depends(get_session)):
    return _detail(_guard(lambda: repo.set_status(session, enquiry_id, body.status)), session=session)


@router.get("/enquiries/{enquiry_id}/versions", response_model=list[VersionInfo])
def list_versions(enquiry_id: int, session: Session = Depends(get_session)):
    e = _guard(lambda: repo.get(session, enquiry_id))
    return [VersionInfo(version=v.version, source=v.source, note=v.note, created_at=iso(v.created_at)) for v in e.versions]


@router.get("/enquiries/{enquiry_id}/versions/{number}", response_model=EnquiryDetail)
def get_version(enquiry_id: int, number: int, session: Session = Depends(get_session)):
    e = _guard(lambda: repo.get(session, enquiry_id))
    return _detail(e, _guard(lambda: repo.get_version(e, number)), session=session)


@router.get("/enquiries/{enquiry_id}/audit", response_model=list[AuditOut])
def audit_trail(enquiry_id: int, session: Session = Depends(get_session)):
    e = _guard(lambda: repo.get(session, enquiry_id))
    return [AuditOut(at=iso(a.at), actor=a.actor, action=a.action, detail=a.detail) for a in e.events]


@router.post("/demo/seed")
def seed_demo(session: Session = Depends(get_session), year: int = Depends(get_current_year)):
    """Loads the sample enquiries (fictional companies) so the queue is not empty. Skips ones already there."""
    existing = {e.company_name for e in repo.list_all(session)}
    created, skipped = [], []
    for path in sorted(FIXTURES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        intake = Intake.model_validate(data["intake"])
        if intake.company_name in existing:
            skipped.append(intake.company_name)
            continue
        _guard(lambda: repo.create(session, intake, year, data.get("confirm_low_eligibility", False)))
        created.append(intake.company_name)
    return {"created": created, "skipped": skipped}


class ResetBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal[True]


@router.post("/demo/reset")
def reset_demo(body: ResetBody, session: Session = Depends(get_session)):
    """Empties the queue so the walkthrough can start from nothing. Needs {"confirm": true} and ALLOW_DEMO_RESET, which is off by default because anyone with the link could use it. It clears the enquiries and what belongs to them
    and nothing else: the daily AI count, saved AI measurements and saved research replays stay."""
    if not get_settings().allow_demo_reset:
        raise HTTPException(403, "Clearing the queue is switched off. Set ALLOW_DEMO_RESET=true where the backend runs, restart it, clear the queue, then switch it off again.")
    counts = repo.delete_all_enquiries(session)
    return {"deleted": counts["enquiries"], "removed": counts}
