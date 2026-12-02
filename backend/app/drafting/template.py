"""Builds the first draft from a template. No AI.

Rule: the template only rearranges what the client said under clear labels. It never adds claims.
Anything missing becomes a visible placeholder: [Consultant to confirm: ...].
Every number comes from the cost engine.
"""
import re
from decimal import Decimal

from ..eligibility.models import CriterionResult, EligibilityResult
from ..engine.models import CalcResult
from ..intake import Intake
from .models import (CostLine, CostSection, Draft, DraftEdit, DraftSection, EDITABLE_SECTIONS, Note, Rating)

PLACEHOLDER = re.compile(r"\[Consultant to confirm: [^\]]+\]")
SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
ANOMALY_FLAGS = {"CAP_APPLIED", "FTE_COST_ODD", "SME_NEAR_THRESHOLD", "YEAR_BEFORE_START", "RETRO_YEARS", "OVERHEAD_UPLIFT"}


def ph(what: str) -> str:
    return f"[Consultant to confirm: {what}]"


def ensure_period(text: str) -> str:
    text = text.strip()
    return text if not text or text[-1] in ".!?:" else text + "."


def words(text: str) -> int:
    return len(text.split())


def eur(x: Decimal) -> str:
    return f"EUR {x:,.2f}"


def _find(placeholders_in: str) -> list[str]:
    return PLACEHOLDER.findall(placeholders_in)


def _criterion(elig: EligibilityResult, cid: str) -> CriterionResult:
    return next(c for c in elig.criteria if c.id == cid)


# --- sections ---------------------------------------------------------------------------------

def _summary(intake: Intake) -> DraftSection:
    head = f"{intake.company_name} ({intake.employees} employees, annual revenue about EUR {intake.annual_revenue:,.0f})."
    about = f"About the company: {ensure_period(intake.company_description)}" if intake.company_description \
        else f"About the company: {ph('what the company does')}"
    goal = f"Project goal: {ensure_period(intake.problem)}" if intake.problem \
        else f"Project goal: {ph('the problem the project is solving')}"
    team = []
    if intake.project_start_year:
        team.append(f"The project started in {intake.project_start_year}.")
    if intake.team_headcount and intake.time_share_percent:
        pct = f"{intake.time_share_percent:g}"
        team.append(f"{intake.team_headcount} people work on it, about {pct}% of their time.")
    paragraphs = [head + " " + about, goal] + ([" ".join(team)] if team else [])
    text = "\n\n".join(paragraphs)

    if not intake.problem:
        rating = Rating(level="weak", reason="No problem statement was given.")
    elif words(intake.problem) < 15 or not intake.company_description:
        why = "The problem statement is short" if words(intake.problem) < 15 else "There is no company description"
        rating = Rating(level="needs_review", reason=f"{why}. Ask the client for more detail.")
    else:
        rating = Rating(level="strong", reason="Problem and company are described in enough detail.")
    return DraftSection(id="summary", heading="Project summary", text=text, rating=rating, placeholders=_find(text))


def _uncertainty(intake: Intake, elig: EligibilityResult) -> DraftSection:
    q = f"Open technical question: {ensure_period(intake.uncertainty)}" if intake.uncertainty \
        else f"Open technical question: {ph('what exactly is technically uncertain, and why existing methods cannot solve it')}"
    n = f"What is new: {ensure_period(intake.novelty)}" if intake.novelty \
        else f"What is new: {ph('what is new compared with existing solutions')}"
    text = q + "\n\n" + n

    unc, new = _criterion(elig, "uncertainty"), _criterion(elig, "new_knowledge")
    detail = f"Technical uncertainty is {unc.status}, new knowledge is {new.status}."
    caveat = " This checks for signals in the text, not whether the case is convincing."
    if unc.status == "missing" and new.status == "missing":
        rating = Rating(level="weak", reason=detail + " Neither is shown in the text." + caveat)
    elif unc.status == "covered" and new.status == "covered":
        if words(intake.uncertainty) < 15:
            rating = Rating(level="needs_review", reason=detail + " The uncertainty text is short. Ask for specifics, such as what result would count as success." + caveat)
        else:
            rating = Rating(level="strong", reason=detail + caveat)
    else:
        rating = Rating(level="needs_review", reason=detail + caveat)
    return DraftSection(id="uncertainty", heading="Statement of technical uncertainty", text=text, rating=rating, placeholders=_find(text))


def _activities(intake: Intake, calc: CalcResult, elig: EligibilityResult) -> DraftSection:
    sentences = [ensure_period(s) for s in (x.strip() for x in SENTENCES.split(intake.approach)) if s][:12]
    bullets = sentences or [ph("planned experiments, tests or work packages")]
    if any(y.contractors > 0 for y in calc.years):
        bullets.append("Part of the work is carried out by an external contractor. "
                       + ph("contractor name, what they do, and that their work is itself R&D"))
    text = "Work planned or under way, in the client's words. Each activity relates to the open technical question above."
    status = _criterion(elig, "systematic").status
    rating = {
        "covered": Rating(level="strong", reason="A systematic approach is shown in the text (experiments, tests or a plan)."),
        "weak": Rating(level="needs_review", reason="The approach is only hinted at. Ask how the work is planned and how results are judged."),
        "missing": Rating(level="weak", reason="No planned experiments, tests or work packages are described."),
    }[status]
    return DraftSection(id="activities", heading="Qualifying R&D activities", text=text, bullets=bullets,
                        rating=rating, placeholders=_find("\n".join(bullets)))


def _costs(calc: CalcResult) -> CostSection:
    years = ", ".join(str(y.year) for y in calc.years)
    rate_pct = f"{(calc.rate * 100).normalize():f}%"
    text = (f"Indicative figures for claim year(s) {years}. Personnel costs are used as given, "
            f"contractor costs count at 70%, and the cap is EUR 12,000,000 eligible costs per year.\n\n"
            f"{calc.sme_reason} Credit rate: {rate_pct}.\n\n"
            f"Total eligible costs: {eur(calc.total_eligible)}. Indicative tax credit: {eur(calc.total_credit)}.")
    lines = [CostLine(year=y.year, personnel=y.personnel, contractors=y.contractors,
                      contractors_eligible=y.contractors_eligible, depreciation=y.depreciation,
                      eligible=y.eligible, credit=y.credit, cap_applied=y.cap_applied) for y in calc.years]
    anomalies = sorted({f.code for f in calc.flags} & ANOMALY_FLAGS)
    if calc.total_eligible == 0:
        rating = Rating(level="weak", reason="No eligible costs were entered.")
    elif anomalies:
        rating = Rating(level="needs_review", reason="Calculated exactly, but the engine raised flags to check: " + ", ".join(anomalies) + ".")
    else:
        rating = Rating(level="strong", reason="Calculated by the cost engine from the figures given. The figures themselves still need client confirmation.")
    return CostSection(text=text, lines=lines, total_eligible=calc.total_eligible, total_credit=calc.total_credit,
                       rate=calc.rate, rating=rating)


# --- notes ------------------------------------------------------------------------------------

def _notes(intake: Intake, calc: CalcResult, elig: EligibilityResult, placeholder_count: int) -> list[Note]:
    notes: list[Note] = [Note(severity="check" if f.severity == "check" else "info", text=f.message, origin="cost_engine")
                         for f in calc.flags]

    if elig.gate.germany == "fail":
        notes.append(Note(severity="warning", text=elig.gate.message, origin="eligibility"))
    elif elig.gate.germany == "unknown":
        notes.append(Note(severity="check", text=elig.gate.message, origin="eligibility"))

    if elig.verdict == "unlikely":
        found = "; ".join(f"'{e.phrase}' ({e.field})" for e in elig.routine_signals)
        notes.append(Note(severity="warning", origin="eligibility",
                          text=f"{elig.headline} Routine-work wording found: {found}. Normal product development does not qualify."))
    elif elig.verdict in ("needs_info", "borderline"):
        notes.append(Note(severity="check", text=elig.headline, origin="eligibility"))
    for c in elig.criteria:
        if c.question:
            notes.append(Note(severity="check", text=f"Ask the client ({c.label.lower()}): {c.question}", origin="eligibility"))
    notes.append(Note(severity="info", text=elig.caveat, origin="eligibility"))

    notes.append(Note(severity="check", origin="template",
                      text="This draft is in English. Check whether the BSFZ application must be filed in German."))
    if placeholder_count:
        notes.append(Note(severity="check", origin="template",
                          text=f"{placeholder_count} placeholder(s) in [square brackets] must be completed before sending."))
    notes.append(Note(severity="info", origin="template",
                      text="Built from a template using only the client's own words and the cost engine's figures. "
                           "A consultant must review and sign off before anything is sent."))
    order = {"warning": 0, "check": 1, "info": 2}
    return sorted(notes, key=lambda n: order[n.severity])


# --- public -----------------------------------------------------------------------------------

def build_draft(intake: Intake, calc: CalcResult, elig: EligibilityResult) -> Draft:
    sections = [_summary(intake), _uncertainty(intake, elig), _activities(intake, calc, elig)]
    costs = _costs(calc)
    open_placeholders = sum(len(s.placeholders) for s in sections)
    title = intake.project_title or f"R&D project at {intake.company_name} {ph('project title')}"
    return Draft(source="template", title=title, title_is_placeholder=not intake.project_title,
                 sections=sections, costs=costs, notes=_notes(intake, calc, elig, open_placeholders + (0 if intake.project_title else 1)))


def refresh_placeholder_note(draft: Draft) -> None:
    """Keeps the 'placeholders left' note true after any change to the text."""
    draft.notes = [n for n in draft.notes if "placeholder(s)" not in n.text]
    left = sum(len(sec.placeholders) for sec in draft.sections) + (1 if draft.title_is_placeholder else 0)
    if left:
        draft.notes.append(Note(severity="check", origin="template",
                                text=f"{left} placeholder(s) in [square brackets] must be completed before sending."))
    order = {"warning": 0, "check": 1, "info": 2}
    draft.notes.sort(key=lambda n: order[n.severity])


class EditError(ValueError):
    pass


def apply_edit(draft: Draft, edit: DraftEdit) -> Draft:
    """A consultant's edit. Text and title only: numbers can never be edited here."""
    unknown = set(edit.sections) - set(EDITABLE_SECTIONS)
    if unknown:
        hint = " Costs come from the cost engine: change the intake figures instead." if "costs" in unknown else ""
        raise EditError(f"Cannot edit section(s): {', '.join(sorted(unknown))}.{hint}")
    new = draft.model_copy(deep=True)
    new.source = "consultant"
    if edit.title is not None:
        new.title, new.title_is_placeholder = edit.title.strip(), False
    for section in new.sections:
        change = edit.sections.get(section.id)
        if not change:
            continue
        if change.text is not None:
            section.text = change.text.strip()
        if change.bullets is not None:
            section.bullets = [b.strip() for b in change.bullets if b.strip()]
        section.placeholders = _find(section.text + "\n" + "\n".join(section.bullets))
        section.edited = True
    refresh_placeholder_note(new)
    return new
