from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .. import intake_docs
from ..ai.client import LLM, get_llm, require_llm
from ..ai.extract import suggest
from ..db import get_session
from .ai import _guard_ai, metered

router = APIRouter(prefix="/api", tags=["intake"])


class SuggestionOut(BaseModel):
    field: str
    label: str
    value: str
    quote: str


class SuggestOut(BaseModel):
    suggestions: list[SuggestionOut]
    dropped: int
    truncated: bool
    kind: str
    chars: int


class TextBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=200_000)


def _read(text: str, kind: str, truncated: bool, session: Session, llm: Optional[LLM]) -> SuggestOut:
    llm = _guard_ai(lambda: require_llm(llm))
    with metered(session, llm, 1) as counted:
        result = _guard_ai(lambda: suggest(counted, text))
    return SuggestOut(suggestions=[SuggestionOut(**s.model_dump()) for s in result.suggestions], dropped=result.dropped,
                      truncated=truncated, kind=kind, chars=len(text))


@router.post("/intake/suggest", response_model=SuggestOut)
def suggest_from_text(body: TextBody, session: Session = Depends(get_session), llm: Optional[LLM] = Depends(get_llm)):
    """Reads pasted text (an email, notes) and suggests values for the form. Nothing is saved."""
    try:
        text, truncated = intake_docs.clean_pasted(body.text)
    except intake_docs.DocumentError as err:
        raise HTTPException(422, str(err))
    return _read(text, "pasted text", truncated, session, llm)


@router.post("/intake/suggest-file", response_model=SuggestOut)
async def suggest_from_file(request: Request, filename: str = Query(min_length=1, max_length=200),
                            session: Session = Depends(get_session), llm: Optional[LLM] = Depends(get_llm)):
    """Reads an uploaded file (sent as the raw request body) and suggests values for the form. Nothing is saved."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > intake_docs.MAX_BYTES:
        raise HTTPException(413, f"That file is larger than {intake_docs.MAX_BYTES // 1_000_000} MB. Paste the relevant text instead.")
    data = await request.body()
    try:
        text, kind, truncated = await run_in_threadpool(intake_docs.extract_text, filename, data)
    except intake_docs.DocumentError as err:
        raise HTTPException(413 if "larger than" in str(err) else 422, str(err))
    return await run_in_threadpool(_read, text, kind, truncated, session, llm)
