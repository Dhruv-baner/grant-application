from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from ..engine import CalcRequest, CalcResult, EngineInputError, calculate

router = APIRouter(prefix="/api", tags=["calculate"])


def get_current_year() -> int:
    return date.today().year


@router.post("/calculate", response_model=CalcResult)
def calculate_credit(req: CalcRequest, current_year: int = Depends(get_current_year)) -> CalcResult:
    """Stateless: works out eligible costs and the indicative credit. Stores nothing."""
    try:
        return calculate(req, current_year)
    except EngineInputError as err:
        raise HTTPException(status_code=422, detail=str(err))
