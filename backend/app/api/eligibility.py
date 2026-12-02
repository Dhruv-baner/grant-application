from fastapi import APIRouter, HTTPException

from ..eligibility import ConfigError, EligibilityRequest, EligibilityResult, screen

router = APIRouter(prefix="/api", tags=["eligibility"])


@router.post("/eligibility", response_model=EligibilityResult)
def check_eligibility(req: EligibilityRequest) -> EligibilityResult:
    """Stateless rule-based triage of the project text. Stores nothing."""
    try:
        return screen(req)
    except ConfigError as err:
        raise HTTPException(status_code=500, detail=str(err))
