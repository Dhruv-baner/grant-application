"""Runs the labelled set through the rules and, if asked, the AI, and puts the numbers in one report."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable, Optional
from unittest import mock

from ..ai.client import LLM
from ..ai.errors import AIError, AIFailed
from ..ai.judge import judge
from ..ai.prompts import PROMPT_VERSION
from ..eligibility import EligibilityRequest, default_config, screen
from ..eligibility.models import GateResult
from . import faithfulness, robustness
from .cases import Case, case_intake, load_cases
from .metrics import by_split, pick_model, pick_policy, policy_summaries, summarise

PASS = GateResult(germany="pass", message="Registered in Germany.")


def rules_verdict(case: Case) -> str:
    return screen(EligibilityRequest(registered_in_germany=True, **case.request.model_dump())).verdict


def _judge_all(llm: LLM, cases: list[Case], model: str, workers: int = 4) -> dict[str, dict]:
    """The AI's verdict per case under one model. A refused or failed answer is recorded, not hidden."""
    def one(case: Case):
        try:
            return case.id, {"verdict": judge(llm, case_intake(case), PASS).result.verdict, "error": None}
        except AIFailed:
            raise                                   # a broken key or model should stop the run, not look like 28 wrong answers
        except AIError as err:
            return case.id, {"verdict": None, "error": f"{err.message} {'; '.join(err.reasons[:1])}".strip()}

    with mock.patch.dict(os.environ, {"AI_MODEL_JUDGE": model}):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return dict(pool.map(one, cases))


def evaluate(cases: list[Case], label_source: str, llm: Optional[LLM] = None, models: Optional[list[str]] = None,
             progress: Callable[[str], None] = lambda _: None, workers: int = 4, extras: bool = True) -> dict:
    rows = [{"id": c.id, "category": c.category, "language": c.language, "split": c.split, "truth": c.truth, "why": c.why,
             "request": c.request.model_dump(), "rules": rules_verdict(c), "ai": {}} for c in cases]
    report: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "label_source": label_source,
        "n_cases": len(cases), "prompt_version": PROMPT_VERSION, "signals_version": default_config().version,
        "rules": summarise(rows, lambda r: r["rules"]), "ai": None, "policies": None, "routing": None,
        "splits": {"rules": by_split(rows, lambda r: r["rules"]), "final": None},
    }
    progress(f"rules: {report['rules']['correct']}/{len(rows)} correct")

    if llm is not None and models:
        by_model, ai_rows = {}, {}
        for model in models:
            progress(f"AI judge with {model} on {len(cases)} cases")
            outcome = _judge_all(llm, cases, model, workers)
            ai_rows[model] = outcome
            for r in rows:
                r["ai"][model] = outcome[r["id"]]["verdict"]
            by_model[model] = summarise(rows, lambda r, m=model: r["ai"][m])
            by_model[model]["discarded"] = sum(o["verdict"] is None for o in outcome.values())
            by_model[model]["errors"] = [{"case": k, "reason": o["error"]} for k, o in outcome.items() if o["error"]][:10]
            progress(f"  {model}: {by_model[model]['correct']}/{len(rows)} correct, {by_model[model]['discarded']} discarded")
        primary = models[-1]                                     # models are given cheapest first, the last is the strongest
        report["ai"] = {"models": by_model, "primary": primary}
        report["policies"] = {m: policy_summaries(rows, m) for m in models}
        report["policy_choice"] = pick_policy(report["policies"][primary])
        # What users get with the AI enabled: the AI's answer where there is one, the rules' answer where there is not.
        report["final"] = summarise(rows, lambda r: r["ai"].get(primary) or r["rules"])
        report["splits"]["final"] = by_split(rows, lambda r: r["ai"].get(primary) or r["rules"])
        report["splits"]["ai"] = by_split(rows, lambda r: r["ai"].get(primary))
        report["routing"] = pick_model(by_model, models)

    # the rows keep only the verdict per model, in a stable shape
    report["rows"] = rows
    if extras:
        report["faithfulness"] = faithfulness.run(cases)
        report["robustness"] = robustness.run()
    return report


def run_default(llm: Optional[LLM] = None, models: Optional[list[str]] = None, progress=lambda _: None) -> dict:
    label_source, cases = load_cases()
    return evaluate(cases, label_source, llm, models, progress)
