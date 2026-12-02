"""AI rewrite of the three text sections. The AI never sees costs or the credit, and its output is checked for
invented numbers and names, lost placeholders and lost labels before it can become a draft version."""
from ..drafting.models import Draft, Note
from ..drafting.template import PLACEHOLDER, ensure_period, refresh_placeholder_note
from ..export.common import KNOWN_LABELS
from ..intake import Intake
from .client import LLM, run_task
from .errors import OutputProblem
from .guards import looks_english, new_names, new_numbers, placeholders, untrusted
from .prompts import WRITER_SYSTEM
from .schemas import WriterOut, parse

SECTIONS = ("summary", "uncertainty", "activities")
NOTE_TEXT = ("Rewritten by AI from the client's text and the previous draft. Compare it with the earlier version: "
             "AI can make a weak case sound stronger than it is.")


def section_text(draft: Draft, sid: str) -> str:
    s = next(x for x in draft.sections if x.id == sid)
    return "\n".join([s.text] + [f"- {b}" for b in s.bullets]).strip()


def facts(intake: Intake) -> str:
    """Every number the AI may use, from the form's numeric fields."""
    parts = [str(intake.employees), f"{intake.annual_revenue:,.0f}", str(intake.annual_revenue)]
    parts += [str(intake.project_start_year or ""), str(intake.team_headcount or "")]
    parts += [f"{intake.time_share_percent:g}" if intake.time_share_percent else ""]
    parts += [str(y.year) for y in intake.years]
    return " ".join(p for p in parts if p)


def sources(intake: Intake, draft: Draft, answers: list[tuple[str, str]] | None = None) -> list[str]:
    free = [intake.company_name, intake.company_description, intake.project_title or "", intake.problem,
            intake.uncertainty, intake.novelty, intake.approach, draft.title]
    given = [f"{q} {a}" for q, a in (answers or [])]
    return free + given + [facts(intake)] + [section_text(draft, s) for s in SECTIONS]


def build_prompt(intake: Intake, draft: Draft, answers: list[tuple[str, str]] | None = None) -> str:
    fields = [untrusted(f, getattr(intake, f) or "(empty)") for f in ("company_description", "problem", "uncertainty", "novelty", "approach")]
    current = [untrusted(f"draft_{s}", section_text(draft, s)) for s in SECTIONS]
    prompt = ("Rewrite the three sections.\n\nWhat the client wrote:\n\n" + "\n\n".join(fields) +
              "\n\nThe current draft of each section:\n\n" + "\n\n".join(current))
    if answers:
        blocks = [untrusted("client_answer", f"Question: {q}\nAnswer: {a}") for q, a in answers]
        prompt += "\n\nThe client's answers to follow-up questions:\n\n" + "\n\n".join(blocks)
    return prompt


def _validate(data: dict, intake: Intake, draft: Draft, answers=None) -> WriterOut:
    out: WriterOut = parse(WriterOut, data)
    src = sources(intake, draft, answers)
    problems: list[str] = []

    new_sections = {
        "summary": out.summary,
        "uncertainty": out.uncertainty,
        "activities": "\n".join([out.activities.intro] + out.activities.bullets),
    }
    if not out.activities.bullets and next(s for s in draft.sections if s.id == "activities").bullets:
        problems.append("The activities section needs at least one bullet.")
    if any(len(b) > 600 for b in out.activities.bullets):
        problems.append("Keep each activity under 600 characters.")

    for sid, text in new_sections.items():
        old = section_text(draft, sid)
        lost = [p for p in placeholders(old) if p not in placeholders(text)]
        if lost:
            problems.append(f"{sid}: these placeholders were removed and must stay exactly as written: {lost}")
        for label in KNOWN_LABELS:
            if f"{label}:" in old and f"{label}:" not in text:
                problems.append(f'{sid}: the label "{label}:" must be kept.')
        nums = new_numbers(text, *src)
        if nums:
            problems.append(f"{sid}: numbers that are not in the client's text: {nums}. Remove them.")
        names = new_names(text, *src)
        if names:
            problems.append(f"{sid}: names or terms that are not in the client's text: {names}. Remove them or put them in a placeholder.")
        if not looks_english(text):
            problems.append(f"{sid}: write in English.")
    if problems:
        raise OutputProblem(problems[:8])
    return out


def rewrite(llm: LLM, intake: Intake, draft: Draft, answers: list[tuple[str, str]] | None = None) -> Draft:
    out = run_task(llm, task="writer", system=WRITER_SYSTEM, user=build_prompt(intake, draft, answers), max_tokens=4000,
                   validate=lambda data: _validate(data, intake, draft, answers))
    new = draft.model_copy(deep=True)
    new.source = "ai"
    for s in new.sections:
        if s.id == "summary":
            s.text = out.summary.strip()
        elif s.id == "uncertainty":
            s.text = out.uncertainty.strip()
        elif s.id == "activities":
            s.text = ensure_period(out.activities.intro) if out.activities.intro.strip() else s.text
            s.bullets = [b.strip() for b in out.activities.bullets if b.strip()]
        s.placeholders = PLACEHOLDER.findall(s.text + "\n" + "\n".join(s.bullets))
        s.edited = False
    new.notes = [n for n in new.notes if n.origin != "ai"] + [Note(severity="check", origin="ai", text=NOTE_TEXT)]
    refresh_placeholder_note(new)
    return new
