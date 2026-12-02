import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_session
from ..drafting.models import Draft
from ..eligibility import EligibilityResult
from ..export import ExportContext, build_docx, build_pdf, export_filename
from ..storage import repo
from .enquiries import _guard

router = APIRouter(prefix="/api", tags=["export"])
log = logging.getLogger("export")

TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


@router.get("/enquiries/{enquiry_id}/export")
def export_draft(
    enquiry_id: int,
    fmt: Literal["docx", "pdf"] = Query(alias="format"),
    version: Optional[int] = Query(default=None, ge=1),
    review_notes: bool = False,
    session: Session = Depends(get_session),
):
    """Downloads a draft as Word or PDF, built from the saved draft. Each export is written to the audit trail."""
    enquiry = _guard(lambda: repo.get(session, enquiry_id))
    latest = repo.latest(enquiry)
    chosen = latest if version is None else _guard(lambda: repo.get_version(enquiry, version))

    ctx = ExportContext(
        company=enquiry.company_name, enquiry_id=enquiry.id, version=chosen.version, latest_version=latest.version,
        status=enquiry.status, draft=Draft.model_validate(chosen.draft),
        eligibility=EligibilityResult.model_validate(chosen.eligibility_result), include_review=review_notes)
    try:
        data = build_docx(ctx) if fmt == "docx" else build_pdf(ctx)
    except Exception:
        log.exception("export failed for enquiry %s", enquiry_id)
        raise HTTPException(500, "Could not create the file. Try again, or copy the text from the screen.")

    repo.log_export(session, enquiry, fmt, chosen.version, review_notes)
    name = export_filename(enquiry.company_name, chosen.version, fmt, review_notes)
    return Response(content=data, media_type=TYPES[fmt], headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
