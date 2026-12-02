"""Saving and loading enquiries. All the business rules around drafts live here, not in the API layer."""
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..drafting.models import Draft, DraftEdit
from ..drafting.template import EditError, apply_edit, build_draft
from ..eligibility import EligibilityResult, screen
from ..engine import CalcResult, EngineInputError, calculate
from ..intake import Intake
from .models import AiFeedback, AiReview, EvalRun, AuditEvent, DraftVersion, Enquiry, ResearchDecision, ResearchRun, utcnow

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


def log_export(session: Session, enquiry: Enquiry, fmt: str, version: int, review_notes: bool) -> None:
    _log(session, enquiry, "exported", format=fmt, version=version, review_notes=review_notes)
    session.commit()


def add_ai_version(session: Session, enquiry_id: int, draft: Draft, note: str, action: str, **detail) -> DraftVersion:
    """A draft made by the AI becomes a new version. Earlier versions, and the consultant's edits in them, stay untouched."""
    enquiry = get(session, enquiry_id)
    if enquiry.status == "sent":
        raise Conflict("This enquiry is marked as sent and is locked.")
    current = latest(enquiry)
    version = DraftVersion(
        enquiry_id=enquiry.id, version=current.version + 1, source="ai", note=note,
        draft=draft.model_dump(mode="json"), intake=current.intake,
        cost_result=current.cost_result, eligibility_result=current.eligibility_result)
    session.add(version)
    enquiry.updated_at = utcnow()
    _log(session, enquiry, action, version=version.version, **detail)
    if enquiry.status == "reviewed":
        enquiry.status = "drafted"
        _log(session, enquiry, "status_changed", to="drafted", reason="AI draft created after review")
    session.commit()
    return version


def save_ai_review(session: Session, enquiry: Enquiry, version: int, payload: dict, **detail) -> AiReview:
    row = AiReview(enquiry_id=enquiry.id, version=version, payload=payload)
    session.add(row)
    _log(session, enquiry, "ai_check", version=version, **detail)
    session.commit()
    return row


def latest_ai_review(session: Session, enquiry_id: int, version: int) -> Optional[AiReview]:
    return session.scalars(select(AiReview).where(AiReview.enquiry_id == enquiry_id, AiReview.version == version)
                           .order_by(AiReview.id.desc())).first()


def save_research_run(session: Session, enquiry: Enquiry, payload: dict, action: str = "research_run") -> ResearchRun:
    row = ResearchRun(enquiry_id=enquiry.id, payload=payload)
    session.add(row)
    session.flush()
    _log(session, enquiry, action, run=row.id, findings=len(payload["findings"]), searches=payload["searches"],
         cached=payload.get("cached", False))
    session.commit()
    return row


def latest_research_run(session: Session, enquiry_id: int) -> Optional[ResearchRun]:
    return session.scalars(select(ResearchRun).where(ResearchRun.enquiry_id == enquiry_id).order_by(ResearchRun.id.desc())).first()


def get_research_run(session: Session, enquiry_id: int, run_id: int) -> ResearchRun:
    row = session.get(ResearchRun, run_id)
    if not row or row.enquiry_id != enquiry_id:
        raise NotFound(f"Enquiry {enquiry_id} has no research run {run_id}.")
    return row


def research_decisions(session: Session, run_id: int) -> dict[int, str]:
    """The latest choice per finding."""
    rows = session.scalars(select(ResearchDecision).where(ResearchDecision.run_id == run_id).order_by(ResearchDecision.id))
    return {r.finding_index: r.decision for r in rows}


def set_research_decision(session: Session, enquiry: Enquiry, run: ResearchRun, index: int, decision: str) -> None:
    if not 0 <= index < len(run.payload["findings"]):
        raise BadInput(f"There is no finding number {index}.")
    session.add(ResearchDecision(run_id=run.id, finding_index=index, decision=decision))
    _log(session, enquiry, "research_decision", run=run.id, finding=index, decision=decision)
    session.commit()


def set_feedback(session: Session, enquiry: Enquiry, version: int, target: str, ref: str, useful: Optional[bool]) -> None:
    get_version(enquiry, version)                       # raises NotFound for a version that does not exist
    session.add(AiFeedback(enquiry_id=enquiry.id, version=version, target=target, ref=ref, useful=useful))
    session.commit()


def _latest_marks(rows) -> dict[tuple, Optional[bool]]:
    latest: dict[tuple, Optional[bool]] = {}
    for r in rows:                                      # rows arrive oldest first, so the last one wins
        latest[(r.enquiry_id, r.version, r.target, r.ref)] = r.useful
    return latest


def feedback_for(session: Session, enquiry_id: int, version: int) -> dict[str, bool]:
    rows = session.scalars(select(AiFeedback).where(AiFeedback.enquiry_id == enquiry_id, AiFeedback.version == version).order_by(AiFeedback.id))
    return {f"{t}:{ref}": v for (_, _, t, ref), v in _latest_marks(rows).items() if v is not None}


def feedback_summary(session: Session) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for (_, _, target, _), useful in _latest_marks(session.scalars(select(AiFeedback).order_by(AiFeedback.id))).items():
        if useful is None:
            continue
        bucket = out.setdefault(target, {"useful": 0, "not_useful": 0})
        bucket["useful" if useful else "not_useful"] += 1
    return out


def save_eval_run(session: Session, scope: str, model: str, payload: dict) -> EvalRun:
    row = EvalRun(scope=scope, model=model, payload=payload)
    session.add(row)
    session.commit()
    return row


def latest_eval_run(session: Session) -> Optional[EvalRun]:
    return session.scalars(select(EvalRun).order_by(EvalRun.id.desc()).limit(1)).first()
