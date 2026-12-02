"""One final answer from two opinions: the rules first, then the AI as a check.

  rules and AI agree            -> that verdict, confirmed
  they disagree, AI verified    -> the AI's verdict, with its reasons (the AI overrides the rules)
  AI off, failed or discarded   -> the rules' verdict, marked as not yet checked
  not registered in Germany     -> not eligible, whatever the AI says (a plain fact, not a judgement)
"""
from typing import Literal, Optional

from pydantic import BaseModel

from ..eligibility.models import EligibilityResult, Verdict

Basis = Literal["confirmed", "ai_override", "rules_only", "gate"]
VERDICT_WORDS = {
    "likely_rd": "likely R&D", "borderline": "borderline", "unlikely": "unlikely to qualify",
    "needs_info": "needs more information", "not_eligible": "not eligible",
}


class FinalEligibility(BaseModel):
    final: EligibilityResult
    basis: Basis
    explanation: str
    rules_verdict: Verdict
    ai_verdict: Optional[Verdict] = None
    ai_error: Optional[str] = None


def combine(rules: EligibilityResult, ai: Optional[EligibilityResult], ai_error: Optional[str] = None) -> FinalEligibility:
    if rules.gate.germany == "fail":
        return FinalEligibility(final=rules, basis="gate", rules_verdict=rules.verdict, ai_verdict=ai.verdict if ai else None,
                                ai_error=ai_error, explanation=rules.gate.message + " This is a plain fact, so the AI cannot change it.")
    if ai is None:
        why = f" ({ai_error})" if ai_error else ""
        return FinalEligibility(final=rules, basis="rules_only", rules_verdict=rules.verdict, ai_error=ai_error,
                                explanation=f"Rules only, not yet checked by AI{why}.")
    if ai.verdict == rules.verdict:
        final = ai.model_copy(update={"headline": f"Confirmed by rules and AI: {ai.headline}"})
        return FinalEligibility(final=final, basis="confirmed", rules_verdict=rules.verdict, ai_verdict=ai.verdict,
                                explanation=f"The rules and the AI both say {VERDICT_WORDS[ai.verdict]}.")
    final = ai.model_copy(update={"headline": f"AI check: {ai.headline}"})
    return FinalEligibility(
        final=final, basis="ai_override", rules_verdict=rules.verdict, ai_verdict=ai.verdict,
        explanation=(f"The rules said {VERDICT_WORDS[rules.verdict]}, the AI said {VERDICT_WORDS[ai.verdict]}. "
                     f"The AI's answer is used because every quote it gave was found in the client's own words. "
                     f"Read its evidence before you rely on it."))
