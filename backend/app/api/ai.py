import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from ..ai import budget
from ..ai.client import LLM, get_llm, require_llm
from ..ai.combine import FinalEligibility, combine
from ..ai.critic import critique
from ..ai.errors import AIError, AIFailed, AIRejected, AIUnavailable
from ..ai.judge import judge
from ..ai.translate import translate_draft
from ..ai.writer import rewrite
from ..config import get_settings
from ..db import get_session
from ..drafting.models import Draft
from ..eligibility import EligibilityResult
from ..engine import CalcResult
from ..intake import Intake
from ..storage import repo
from .enquiries import EnquiryDetail, _detail, _guard, iso

router = APIRouter(prefix="/api", tags=["ai"])
log = logging.getLogger("ai")


class CriticOut(BaseModel):
    overall: str
    points: list[dict]


class AiReviewOut(BaseModel):
    version: int
    created_at: str
    models: dict[str, str]
    final: FinalEligibility
    rules: EligibilityResult
    ai: Optional[EligibilityResult] = None
    questions: list[str] = []
    critic: Optional[CriticOut] = None
    errors: list[str] = []


def _ai_http(err: AIError) -> HTTPException:
    status = {"ai_unavailable": 503, "ai_failed": 502, "ai_rejected": 502, "ai_limit": 429}.get(err.code, 502)
    return HTTPException(status, {"code": err.code, "message": err.message, "reasons": err.reasons})


def _guard_ai(fn):
    try:
        return fn()
    except AIError as err:
        raise _ai_http(err)
    except HTTPException:
        raise


@contextmanager
def metered(session: Session, llm, needed: int):
    """Checks the day's allowance first, counts every call made inside the block, and records them even if the block fails."""
    _guard_ai(lambda: budget.check(session, needed))
    counting = budget.CountingLLM(llm)
    try:
        yield counting
    finally:
        budget.record(session, counting.calls)


class UsageOut(BaseModel):
    used: int
    limit: int
    unlimited: bool


@router.get("/ai/usage", response_model=UsageOut)
def usage(session: Session = Depends(get_session)):
    """How many AI calls have been made today (UTC), and the daily limit."""
    return UsageOut(used=budget.used(session), limit=budget.limit(), unlimited=budget.limit() == 0)


def _out(row) -> AiReviewOut:
    return AiReviewOut(**row.payload, created_at=iso(row.created_at))


def _version(session: Session, enquiry_id: int, number: Optional[int]):
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    chosen = repo.latest(enquiry) if number is None else _guard(lambda: repo.get_version(enquiry, number))
    return enquiry, chosen


@router.get("/enquiries/{enquiry_id}/ai/review", response_model=Optional[AiReviewOut])
def get_review(enquiry_id: int, version: Optional[int] = Query(default=None, ge=1), session: Session = Depends(get_session)):
    """The latest AI check for a version, or null if there has not been one."""
    enquiry, chosen = _version(session, enquiry_id, version)
    row = repo.latest_ai_review(session, enquiry.id, chosen.version)
    return _out(row) if row else None


@router.post("/enquiries/{enquiry_id}/ai/check", response_model=AiReviewOut)
def check(enquiry_id: int, version: Optional[int] = Query(default=None, ge=1), session: Session = Depends(get_session),
          llm: Optional[LLM] = Depends(get_llm)):
    """The AI checks the R&D question and critiques the draft. Rules and AI are then combined into one answer."""
    llm = _guard_ai(lambda: require_llm(llm))
    enquiry, chosen = _version(session, enquiry_id, version)
    intake, draft = Intake.model_validate(chosen.intake), Draft.model_validate(chosen.draft)
    rules = EligibilityResult.model_validate(chosen.eligibility_result)
    settings = get_settings()

    with metered(session, llm, 2) as llm:
        skip_judge = rules.gate.germany == "fail"        # a plain fact the AI cannot change: do not pay for the call
        with ThreadPoolExecutor(max_workers=2) as pool:
            jf = None if skip_judge else pool.submit(judge, llm, intake, rules.gate)
            cf = pool.submit(critique, llm, draft)
            results, errors, failures = {}, [], []
            for name, fut in (("judge", jf), ("critic", cf)):
                if fut is None:
                    continue
                try:
                    results[name] = fut.result()
                except AIError as err:
                    failures.append(err)
                    detail = f" ({'; '.join(err.reasons[:2])})" if err.reasons else ""
                    errors.append(f"{'R&D check' if name == 'judge' else 'Reviewer'}: {err.message}{detail}")
                except Exception:                                    # a bug must not look like an AI answer
                    log.exception("unexpected error in AI task %s", name)
                    failures.append(AIFailed("Something went wrong inside the AI step. See the backend log."))
                    errors.append(f"{name}: something went wrong inside the AI step.")

        attempted = (0 if skip_judge else 1) + 1
        if len(failures) == attempted:                           # nothing worked: say why, save nothing
            raise _ai_http(failures[0])

        judged = results.get("judge")
        combined = combine(rules, judged.result if judged else None,
                           ai_error=next((e for e in errors if e.startswith("R&D check")), None))
        critic = results.get("critic")
        out = {
            "version": chosen.version,
            "models": {t: settings.model_for(t) for t in ("judge", "critic")},
            "final": combined.model_dump(mode="json"), "rules": rules.model_dump(mode="json"),
            "ai": judged.result.model_dump(mode="json") if judged else None,
            "questions": judged.questions if judged else [],
            "critic": {"overall": critic.overall, "points": critic.points} if critic else None,
            "errors": errors,
        }
        row = repo.save_ai_review(session, enquiry, chosen.version, out, basis=combined.basis, errors=len(errors),
                                  models=out["models"])
        return _out(row)




def _latest_english(session: Session, enquiry_id: int):
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    if enquiry.status == "sent":
        raise HTTPException(409, "This enquiry is marked as sent and is locked.")
    current = repo.latest(enquiry)
    return enquiry, current, Intake.model_validate(current.intake), Draft.model_validate(current.draft)


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=600)
    answer: str = Field(min_length=1, max_length=2000)

    @field_validator("question", "answer", mode="before")
    @classmethod
    def tidy(cls, v):
        return v.replace("\x00", "").strip() if isinstance(v, str) else v


class RewriteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[Answer] = Field(default=[], max_length=5)


@router.post("/enquiries/{enquiry_id}/ai/rewrite", response_model=EnquiryDetail)
def ai_rewrite(enquiry_id: int, body: RewriteBody = RewriteBody(), session: Session = Depends(get_session),
               llm: Optional[LLM] = Depends(get_llm)):
    """Rewrites the text sections in BSFZ style, using the client's answers to follow-up questions if there are any.
    The result is a new version, and nothing is overwritten."""
    llm = _guard_ai(lambda: require_llm(llm))
    enquiry, current, intake, draft = _latest_english(session, enquiry_id)
    if draft.language != "en":
        raise HTTPException(409, "The rewrite works on the English draft. Open an English version and rewrite that.")
    with metered(session, llm, 1) as llm:
        pairs = [(a.question, a.answer) for a in body.answers if a.answer]
        new = _guard_ai(lambda: rewrite(llm, intake, draft, pairs))
    used = f" using {len(pairs)} answer{'s' if len(pairs) != 1 else ''}" if pairs else ""
    _guard(lambda: repo.add_ai_version(session, enquiry.id, new, f"AI rewrite of version {current.version}{used}",
                                       "ai_rewrite", model=get_settings().model_for("writer"), answers=len(pairs)))
    return _detail(repo.get(session, enquiry.id), session=session)


@router.post("/enquiries/{enquiry_id}/ai/translate", response_model=EnquiryDetail)
def ai_translate(enquiry_id: int, session: Session = Depends(get_session), llm: Optional[LLM] = Depends(get_llm)):
    """Creates a German version of the latest draft as a new version. The English version stays."""
    llm = _guard_ai(lambda: require_llm(llm))
    enquiry, current, intake, draft = _latest_english(session, enquiry_id)
    if draft.language == "de":
        raise HTTPException(409, "The latest version is already German. Open an English version to translate it again.")
    calc = CalcResult.model_validate(current.cost_result)
    with metered(session, llm, 2) as llm:
        result = _guard_ai(lambda: translate_draft(llm, draft, intake, calc))
    _guard(lambda: repo.add_ai_version(session, enquiry.id, result.draft, f"German translation of version {current.version}",
                                       "ai_translate", model=get_settings().model_for("translate"),
                                       back_translation=bool(result.draft.back_translation)))
    return _detail(repo.get(session, enquiry.id), session=session)
