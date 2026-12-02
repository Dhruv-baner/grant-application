"""The AI check of the R&D question. It reads the client's text from scratch and never sees the rules' verdict.
Every quote it gives must appear word for word in what the client wrote, or the answer is not used."""
from dataclasses import dataclass

from ..eligibility.config import default_config
from ..eligibility.models import CriterionResult, EligibilityResult, Evidence, GateResult
from ..intake import Intake
from .client import LLM, run_task
from .errors import OutputProblem
from .guards import quote_found, untrusted
from .prompts import JUDGE_SYSTEM
from .schemas import JudgeOut, parse

FIELDS = ("problem", "uncertainty", "novelty", "approach")
SCORE = {"covered": 2.0, "weak": 1.0, "missing": 0.0}
AI_CAVEAT = "AI assessment. It can be wrong, so read the quoted evidence. Every quote was checked against the client's own words."


@dataclass
class JudgeResult:
    result: EligibilityResult
    questions: list[str]


def build_prompt(intake: Intake) -> str:
    blocks = [untrusted(f, getattr(intake, f) or "(empty)") for f in FIELDS]
    return "Assess this project description.\n\n" + "\n\n".join(blocks)


def _validate(data: dict, intake: Intake, gate: GateResult) -> JudgeResult:
    out: JudgeOut = parse(JudgeOut, data)
    problems: list[str] = []

    ids = [c.id for c in out.criteria]
    if sorted(ids) != ["new_knowledge", "systematic", "uncertainty"]:
        problems.append("Give exactly one entry for each of new_knowledge, uncertainty and systematic.")

    for c in out.criteria:
        if c.status == "covered" and not c.quotes:
            problems.append(f"{c.id} is marked covered but has no supporting quote.")
        for q in c.quotes:
            if not quote_found(q.text, getattr(intake, q.field)):
                problems.append(f'The quote "{q.text[:80]}" was not found word for word in the field "{q.field}".')
    for q in out.routine_signals:
        if not quote_found(q.text, getattr(intake, q.field)):
            problems.append(f'The routine-work quote "{q.text[:80]}" was not found word for word in the field "{q.field}".')

    status = {c.id: c.status for c in out.criteria}
    if out.verdict == "likely_rd" and "missing" in status.values():
        problems.append("The verdict likely_rd contradicts a criterion marked missing.")
    if out.verdict == "unlikely" and all(s == "covered" for s in status.values()) and not out.routine_signals:
        problems.append("The verdict unlikely contradicts all three criteria being covered with no routine signals.")
    if problems:
        raise OutputProblem(problems[:8])

    config = default_config()
    criteria = []
    for cid, cc in config.criteria.items():
        c = next(x for x in out.criteria if x.id == cid)
        criteria.append(CriterionResult(
            id=cid, label=cc.label, status=c.status, score=SCORE[c.status],
            evidence=[Evidence(signal_id="ai", field=q.field, phrase=q.text, sentence=q.text) for q in c.quotes][:4],
            question=None if c.status == "covered" else (c.reason or cc.question)))
    routine = [Evidence(signal_id="ai", field=q.field, phrase=q.text, sentence=q.text) for q in out.routine_signals][:6]
    result = EligibilityResult(
        source="ai", verdict=out.verdict, headline=out.headline.strip(), gate=gate, criteria=criteria,
        routine_signals=routine, routine_score=float(len(routine)), negated=[],
        requires_confirmation=out.verdict in ("unlikely", "not_eligible"), caveat=AI_CAVEAT, config_version="ai-1")
    questions = [q.strip() for q in out.questions if q.strip()][:5]
    return JudgeResult(result=result, questions=questions)


def judge(llm: LLM, intake: Intake, gate: GateResult) -> JudgeResult:
    return run_task(llm, task="judge", system=JUDGE_SYSTEM, user=build_prompt(intake), max_tokens=2000,
                    validate=lambda data: _validate(data, intake, gate))
