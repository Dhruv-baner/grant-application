import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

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


def _summary(e: Enquiry, session: Session) -> EnquirySummary:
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
        warnings=sum(n.severity == "warning" for n in draft.notes), checks=sum(n.severity == "check" for n in draft.notes))


def _detail(e: Enquiry, v: Optional[DraftVersion] = None) -> EnquiryDetail:
    v = v or repo.latest(e)
    return EnquiryDetail(
        id=e.id, status=e.status, created_at=iso(e.created_at), updated_at=iso(e.updated_at), version=v.version,
        source=v.source, intake=Intake.model_validate(v.intake), draft=Draft.model_validate(v.draft),
        cost=CalcResult.model_validate(v.cost_result), eligibility=EligibilityResult.model_validate(v.eligibility_result))


class CreateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intake: Intake
    confirm_low_eligibility: bool = False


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
def create_enquiry(body: CreateBody, session: Session = Depends(get_session), year: int = Depends(get_current_year)):
    e = _guard(lambda: repo.create(session, body.intake, year, body.confirm_low_eligibility))
    return _detail(e)


@router.get("/enquiries", response_model=list[EnquirySummary])
def list_enquiries(session: Session = Depends(get_session)):
    return [_summary(e, session) for e in repo.list_all(session)]


@router.get("/enquiries/{enquiry_id}", response_model=EnquiryDetail)
def get_enquiry(enquiry_id: int, session: Session = Depends(get_session)):
    return _detail(_guard(lambda: repo.get(session, enquiry_id)))


@router.put("/enquiries/{enquiry_id}/intake", response_model=EnquiryDetail)
def update_intake(enquiry_id: int, body: CreateBody, session: Session = Depends(get_session),
                  year: int = Depends(get_current_year)):
    _guard(lambda: repo.update_intake(session, enquiry_id, body.intake, year, body.confirm_low_eligibility))
    return _detail(repo.get(session, enquiry_id))


@router.put("/enquiries/{enquiry_id}/draft", response_model=EnquiryDetail)
def edit_draft(enquiry_id: int, body: DraftEdit, session: Session = Depends(get_session)):
    _guard(lambda: repo.edit_draft(session, enquiry_id, body))
    return _detail(repo.get(session, enquiry_id))


@router.patch("/enquiries/{enquiry_id}/status", response_model=EnquiryDetail)
def change_status(enquiry_id: int, body: StatusBody, session: Session = Depends(get_session)):
    return _detail(_guard(lambda: repo.set_status(session, enquiry_id, body.status)))


@router.get("/enquiries/{enquiry_id}/versions", response_model=list[VersionInfo])
def list_versions(enquiry_id: int, session: Session = Depends(get_session)):
    e = _guard(lambda: repo.get(session, enquiry_id))
    return [VersionInfo(version=v.version, source=v.source, note=v.note, created_at=iso(v.created_at)) for v in e.versions]


@router.get("/enquiries/{enquiry_id}/versions/{number}", response_model=EnquiryDetail)
def get_version(enquiry_id: int, number: int, session: Session = Depends(get_session)):
    e = _guard(lambda: repo.get(session, enquiry_id))
    return _detail(e, _guard(lambda: repo.get_version(e, number)))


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
