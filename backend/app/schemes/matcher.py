"""Matches an enquiry against every scheme in the registry. Rules, not AI: each verdict can be explained in a sentence."""
from typing import Literal, Optional

from pydantic import BaseModel

from ..eligibility.models import EligibilityResult
from ..intake import Intake
from ..research.models import Finding
from .registry import registry

Verdict = Literal["likely_fit", "possible", "unlikely", "needs_info", "not_applicable"]
FIT = {"likely_rd": "likely_fit", "borderline": "possible", "unlikely": "unlikely", "needs_info": "needs_info", "not_eligible": "not_applicable"}


class SchemeMatch(BaseModel):
    scheme_id: str
    name: str
    verdict: Verdict
    reasons: list[str]
    open_questions: list[str]
    to_verify: list[str]
    status_note: str


def _rd_reasons(final: EligibilityResult) -> list[str]:
    return [f"R&D check: {final.headline}"] + [f"{c.label}: {c.status}." for c in final.criteria]


def _fzulg(s, intake: Intake, final: EligibilityResult, findings: list[Finding]) -> SchemeMatch:
    questions = [c.question for c in final.criteria if c.question]
    if final.gate.germany == "fail":
        return SchemeMatch(scheme_id=s.id, name=s.name, verdict="not_applicable", to_verify=s.to_verify, status_note=s.status_note,
                           reasons=[final.gate.message], open_questions=[])
    reasons = _rd_reasons(final)
    if final.gate.germany == "unknown":
        questions.insert(0, "Is the company registered in Germany?")
    sme = intake.employees < 250 and intake.annual_revenue <= 50_000_000
    reasons.append(f"Counted as {'an SME (35%)' if sme else 'not an SME (25%)'} on the form: {intake.employees} employees, revenue EUR {intake.annual_revenue:,.0f}.")
    for f in findings:
        if f.tag == "EMPLOYEES" and f.value and f.value.isdigit() and int(f.value) >= 250 > intake.employees:
            questions.append(f"A source says about {f.value} employees. Confirm the headcount, because 250 or more means no SME rate.")
        if f.tag == "GROUP":
            questions.append("Linked companies were found. Does the SME test still hold across the group?")
    return SchemeMatch(scheme_id=s.id, name=s.name, verdict=FIT[final.verdict], reasons=reasons, open_questions=questions,
                       to_verify=s.to_verify, status_note=s.status_note)


def _wbso(s, intake: Intake, final: EligibilityResult, findings: list[Finding], netherlands: Optional[bool]) -> SchemeMatch:
    if netherlands is False:
        return SchemeMatch(scheme_id=s.id, name=s.name, verdict="not_applicable", to_verify=s.to_verify, status_note=s.status_note,
                           reasons=["The company has no Dutch payroll, and WBSO is a reduction of Dutch payroll tax."], open_questions=[])
    if netherlands is None:
        return SchemeMatch(scheme_id=s.id, name=s.name, verdict="needs_info", to_verify=s.to_verify, status_note=s.status_note,
                           reasons=["Not known whether the company has employees on a Dutch payroll."],
                           open_questions=["Does the company have employees, or a subsidiary, in the Netherlands?"])
    verdict = FIT[final.verdict]
    verdict = "possible" if verdict == "likely_fit" else verdict     # never 'likely': the Dutch S&O definition was not assessed
    reasons = ["The company has a Dutch presence."] + _rd_reasons(final)
    reasons.append("WBSO uses its own, narrower definition of research and development. The R&D check above is for the German test.")
    return SchemeMatch(scheme_id=s.id, name=s.name, verdict=verdict, reasons=reasons, open_questions=[
        "How many R&D hours and how much R&D wage does the Dutch entity have?",
        "Does the project meet the Dutch S&O definition?"], to_verify=s.to_verify, status_note=s.status_note)


def match_schemes(intake: Intake, final: EligibilityResult, findings: list[Finding], netherlands: Optional[bool]) -> list[SchemeMatch]:
    """`findings` are the ones the consultant has not rejected. `netherlands` is the consultant's answer, or None if unknown."""
    out = []
    for s in registry():
        out.append(_fzulg(s, intake, final, findings) if s.id == "fzulg"
                   else _wbso(s, intake, final, findings, netherlands) if s.id == "wbso"
                   else SchemeMatch(scheme_id=s.id, name=s.name, verdict="needs_info", to_verify=s.to_verify, status_note=s.status_note,
                                    reasons=["No matching rules have been written for this scheme yet."], open_questions=[]))
    return out
