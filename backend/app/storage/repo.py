"""Saving and loading enquiries. All the business rules around drafts live here, not in the API layer."""
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..drafting.models import Draft, DraftEdit
from ..drafting.template import EditError, apply_edit, build_draft
from ..eligibility import EligibilityResult, screen
from ..engine import CalcResult, EngineInputError, calculate
from ..intake import Intake
from .models import AuditEvent, DraftVersion, Enquiry, utcnow

STATUSES = ("new", "drafted", "reviewed", "sent")
TRANSITIONS = {
    "drafted": {"reviewed"},
    "reviewed": {"sent", "drafted"},     # drafted again = reopened
    "sent": set(),
}


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    """A rule stopped the action (locked draft, bad status change). Message is safe to show."""


class ConfirmationRequired(Exception):
    def __init__(self, eligibility: EligibilityResult):
        self.eligibility = eligibility


class BadInput(ValueError):
    """The input cannot be calculated. Message is safe to show."""


def _log(session: Session, enquiry: Enquiry, action: str, **detail) -> None:
    session.add(AuditEvent(enquiry_id=enquiry.id, action=action, detail=detail))


def _compute(intake: Intake, current_year: int, confirm: bool) -> tuple[CalcResult, EligibilityResult, Draft]:
    try:
        calc = calculate(intake.to_calc_request(), current_year)
    except EngineInputError as err:
        raise BadInput(str(err)) from err
    elig = screen(intake.to_eligibility_request())
    if elig.requires_confirmation and not confirm:
        raise ConfirmationRequired(elig)
    return calc, elig, build_draft(intake, calc, elig)


def _add_version(session: Session, enquiry: Enquiry, draft: Draft, intake: Intake, calc: CalcResult,
                 elig: EligibilityResult, note: Optional[str] = None) -> DraftVersion:
    number = (enquiry.versions[-1].version + 1) if enquiry.versions else 1
    version = DraftVersion(
        enquiry_id=enquiry.id, version=number, source=draft.source, note=note,
        draft=draft.model_dump(mode="json"), intake=intake.model_dump(mode="json"),
        cost_result=calc.model_dump(mode="json"), eligibility_result=elig.model_dump(mode="json"))
    session.add(version)
    session.flush()
    session.refresh(enquiry)
    enquiry.updated_at = utcnow()
    return version


def get(session: Session, enquiry_id: int) -> Enquiry:
    enquiry = session.get(Enquiry, enquiry_id)
    if not enquiry:
        raise NotFound(f"Enquiry {enquiry_id} does not exist.")
    return enquiry


def latest(enquiry: Enquiry) -> DraftVersion:
    return enquiry.versions[-1]


def create(session: Session, intake: Intake, current_year: int, confirm: bool = False) -> Enquiry:
    calc, elig, draft = _compute(intake, current_year, confirm)
    enquiry = Enquiry(company_name=intake.company_name, intake=intake.model_dump(mode="json"), status="drafted")
    session.add(enquiry)
    session.flush()
    _log(session, enquiry, "created", company=intake.company_name)
    if elig.requires_confirmation:
        _log(session, enquiry, "low_eligibility_confirmed", verdict=elig.verdict)
    _add_version(session, enquiry, draft, intake, calc, elig, note="First draft from template")
    _log(session, enquiry, "draft_generated", version=1, source="template")
    session.commit()
    return enquiry


def list_all(session: Session) -> list[Enquiry]:
    return list(session.scalars(select(Enquiry).order_by(Enquiry.updated_at.desc(), Enquiry.id.desc())))


def edit_draft(session: Session, enquiry_id: int, edit: DraftEdit) -> DraftVersion:
    enquiry = get(session, enquiry_id)
    if enquiry.status == "sent":
        raise Conflict("This enquiry is marked as sent and is locked.")
    current = latest(enquiry)
    try:
        new_draft = apply_edit(Draft.model_validate(current.draft), edit)
    except EditError as err:
        raise BadInput(str(err)) from err
    version = DraftVersion(
        enquiry_id=enquiry.id, version=current.version + 1, source="consultant", note="Consultant edit",
        draft=new_draft.model_dump(mode="json"), intake=current.intake,
        cost_result=current.cost_result, eligibility_result=current.eligibility_result)
    session.add(version)
    enquiry.updated_at = utcnow()
    _log(session, enquiry, "draft_edited", version=version.version, sections=sorted(edit.sections), title="title" if edit.title else None)
    if enquiry.status == "reviewed":
        enquiry.status = "drafted"
        _log(session, enquiry, "status_changed", to="drafted", reason="draft edited after review")
    session.commit()
    return version


def update_intake(session: Session, enquiry_id: int, intake: Intake, current_year: int, confirm: bool = False) -> DraftVersion:
    enquiry = get(session, enquiry_id)
    if enquiry.status == "sent":
        raise Conflict("This enquiry is marked as sent and is locked.")
    calc, elig, draft = _compute(intake, current_year, confirm)
    enquiry.intake = intake.model_dump(mode="json")
    enquiry.company_name = intake.company_name
    version = _add_version(session, enquiry, draft, intake, calc, elig, note="Regenerated from updated intake")
    _log(session, enquiry, "intake_updated", version=version.version)
    if enquiry.status == "reviewed":
        enquiry.status = "drafted"
        _log(session, enquiry, "status_changed", to="drafted", reason="intake changed after review")
    session.commit()
    return version


def set_status(session: Session, enquiry_id: int, new_status: str) -> Enquiry:
    enquiry = get(session, enquiry_id)
    if new_status not in TRANSITIONS.get(enquiry.status, set()):
        allowed = ", ".join(sorted(TRANSITIONS.get(enquiry.status, set()))) or "nothing (final)"
        raise Conflict(f"Cannot change status from '{enquiry.status}' to '{new_status}'. Allowed: {allowed}.")
    _log(session, enquiry, "status_changed", **{"from": enquiry.status, "to": new_status})
    enquiry.status = new_status
    enquiry.updated_at = utcnow()
    session.commit()
    return enquiry


def get_version(enquiry: Enquiry, number: int) -> DraftVersion:
    for v in enquiry.versions:
        if v.version == number:
            return v
    raise NotFound(f"Enquiry {enquiry.id} has no version {number}.")
