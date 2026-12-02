from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..eligibility import EligibilityResult
from ..intake import Intake
from ..research.models import Finding
from ..schemes.matcher import SchemeMatch, match_schemes
from ..schemes.registry import Scheme, comparison, registry
from ..storage import repo
from .enquiries import _guard

router = APIRouter(prefix="/api", tags=["schemes"])


class SchemesOut(BaseModel):
    schemes: list[Scheme]
    comparison: dict


class MatchOut(BaseModel):
    matches: list[SchemeMatch]
    comparison: dict
    netherlands: Optional[bool]
    netherlands_from: str                 # "consultant", "research" or "unknown"
    final_basis: str                      # "ai" when the R&D answer includes an AI check, else "rules"


@router.get("/schemes", response_model=SchemesOut)
def list_schemes():
    """The scheme registry, with every fact's source and the date it was checked."""
    return SchemesOut(schemes=list(registry()), comparison=comparison())


@router.get("/enquiries/{enquiry_id}/schemes", response_model=MatchOut)
def match(enquiry_id: int, netherlands: Optional[bool] = Query(default=None), session: Session = Depends(get_session)):
    """Which schemes fit this enquiry. Uses the final R&D answer and any research findings the consultant has not rejected."""
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    version = repo.latest(enquiry)
    intake = Intake.model_validate(version.intake)
    review = repo.latest_ai_review(session, enquiry.id, version.version)
    final = EligibilityResult.model_validate(review.payload["final"]["final"] if review else version.eligibility_result)

    findings: list[Finding] = []
    accepted_nl = False
    run = repo.latest_research_run(session, enquiry.id)
    if run:
        from .research import build_out
        out = build_out(session, enquiry, run)
        findings = [Finding(**f.model_dump(exclude={"index", "decision"})) for f in out.findings if f.decision != "rejected"]
        accepted_nl = any(f.tag == "NETHERLANDS" and f.decision == "accepted" for f in out.findings)

    if netherlands is not None:
        nl, source = netherlands, "consultant"
    elif accepted_nl:
        nl, source = True, "research"
    else:
        nl, source = None, "unknown"
    return MatchOut(matches=match_schemes(intake, final, findings, nl), comparison=comparison(), netherlands=nl,
                    netherlands_from=source, final_basis="ai" if review else "rules")
