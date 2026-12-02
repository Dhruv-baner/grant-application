"""The sceptical BSFZ reviewer. It reads the draft text only (never the money figures) and every point must quote the draft."""
from dataclasses import dataclass

from ..drafting.models import Draft
from .client import LLM, run_task
from .errors import OutputProblem
from .guards import quote_found, untrusted
from .prompts import CRITIC_SYSTEM
from .schemas import CriticOut, parse

SECTIONS = ("summary", "uncertainty", "activities")


@dataclass
class CriticResult:
    overall: str
    points: list[dict]        # section, severity, quote, comment


def section_text(draft: Draft, sid: str) -> str:
    s = next(x for x in draft.sections if x.id == sid)
    return "\n".join([s.text] + [f"- {b}" for b in s.bullets]).strip()


def build_prompt(draft: Draft) -> str:
    blocks = [untrusted(sid, section_text(draft, sid)) for sid in SECTIONS]
    return "Review this draft application.\n\n" + "\n\n".join(blocks)


def _validate(data: dict, draft: Draft) -> CriticResult:
    out: CriticOut = parse(CriticOut, data)
    problems = [f'The quote "{p.quote[:80]}" was not found word for word in the section "{p.section}".'
                for p in out.points if not quote_found(p.quote, section_text(draft, p.section))]
    if problems:
        raise OutputProblem(problems[:8])
    order = {"major": 0, "minor": 1}
    points = sorted((p.model_dump() for p in out.points), key=lambda p: order[p["severity"]])[:8]
    return CriticResult(overall=out.overall.strip(), points=points)


def critique(llm: LLM, draft: Draft) -> CriticResult:
    return run_task(llm, task="critic", system=CRITIC_SYSTEM, user=build_prompt(draft), max_tokens=2000,
                    validate=lambda data: _validate(data, draft))
