"""Rule-based R&D triage.

This is a first-pass checklist, not a judge. It reports which of the BSFZ criteria the text
covers, shows the evidence, and says what is missing. It cannot read meaning: a routine project
written with the right words can score well, and real R&D written in plain words can score low.
The AI judge (a later step) fills the same result shape and measures against this baseline.
"""
import re
from functools import lru_cache

from .config import ROUTINE, SignalConfig, default_config
from .substance import specificity
from .models import (CriterionResult, EligibilityRequest, EligibilityResult, Evidence, GateResult)

FIELDS = ("problem", "uncertainty", "novelty", "approach")
COVERED_AT = 2.0          # criterion score needed to count as covered
ROUTINE_STRONG_AT = 2.0   # routine score that counts as a strong routine signal
MIN_WORDS = 20            # fewer words than this across all fields: not enough to judge
OTHER_FIELD_FACTOR = 0.5  # words outside the criterion's own field count half
MIN_SPECIFIC = 0.30       # share of project-specific words in the claims below which they read as hollow. On the development set the two
                          # buzzword cases sit at 0.07 and 0.22 and every real description at 0.42 or more, so this is in the empty gap.
MIN_CLAIM_WORDS = 8       # the check needs at least this many words to mean anything
NEGATORS = {"not", "no", "never", "without", "kein", "keine", "keinen", "keinem", "nicht", "ohne", "nie"}
CAVEAT = ("Keyword triage only. It cannot read meaning, so a routine project written with the right "
          "words can score well. Treat it as a checklist and read the evidence.")

_SENTENCES = re.compile(r"(?<=[.!?;])\s+|\n+")


@lru_cache(maxsize=None)
def _compile(phrase: str) -> re.Pattern:
    infix = phrase.startswith("*")
    body = r"[\s\-]+".join(re.escape(part) for part in phrase.lstrip("*").split())
    return re.compile(body if infix else r"\b" + body, re.IGNORECASE | re.UNICODE)


def _negated(sentence: str, start: int) -> bool:
    before = re.findall(r"\w+", sentence[:start].lower())[-3:]
    return any(word in NEGATORS for word in before)


def _clip(text: str, limit: int = 240) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _find_hits(texts: dict[str, str], config: SignalConfig) -> dict[str, list[Evidence]]:
    """For each signal and field, keep the first real match, or else the first negated one."""
    hits: dict[str, list[Evidence]] = {}
    for signal in config.signals:
        patterns = [_compile(p) for p in signal.phrases]
        for field in FIELDS:
            real = negated = None
            for sentence in filter(None, (s.strip() for s in _SENTENCES.split(texts[field]))):
                for pattern in patterns:
                    m = pattern.search(sentence)
                    if not m:
                        continue
                    ev = Evidence(signal_id=signal.id, field=field, phrase=m.group(0),
                                  sentence=_clip(sentence), negated=_negated(sentence, m.start()))
                    if ev.negated:
                        negated = negated or ev
                    else:
                        real = real or ev
                if real:
                    break
            if real or negated:
                hits.setdefault(signal.id, []).append(real or negated)
    return hits


def _status(score: float) -> str:
    return "covered" if score >= COVERED_AT else "weak" if score > 0 else "missing"


def screen(req: EligibilityRequest, config: SignalConfig | None = None) -> EligibilityResult:
    config = config or default_config()
    texts = {f: getattr(req, f) for f in FIELDS}
    weights = {s.id: s for s in config.signals}
    hits = _find_hits(texts, config)

    # Gate: registered in Germany
    if req.registered_in_germany is True:
        gate = GateResult(germany="pass", message="Registered in Germany.")
    elif req.registered_in_germany is False:
        gate = GateResult(germany="fail", message="Not registered in Germany. The Forschungszulage is a German tax credit.")
    else:
        gate = GateResult(germany="unknown", message="Not stated whether the company is registered in Germany. Confirm before going further.")

    criteria: list[CriterionResult] = []
    for cid, cc in config.criteria.items():
        score, evidence = 0.0, []
        for sid, evs in hits.items():
            sig = weights[sid]
            if sig.criterion != cid:
                continue
            best = 0.0
            for ev in evs:
                if ev.negated:
                    continue
                factor = 1.0 if ev.field == cc.primary_field else OTHER_FIELD_FACTOR
                best = max(best, sig.weight * factor)
                evidence.append(ev)
            score += best
        evidence.sort(key=lambda e: (e.field != cc.primary_field, e.signal_id))
        status = _status(score)
        criteria.append(CriterionResult(
            id=cid, label=cc.label, status=status, score=round(score, 2), evidence=evidence[:8],
            question=None if status == "covered" else cc.question))

    routine_evidence, routine_score = [], 0.0
    for sid, evs in hits.items():
        sig = weights[sid]
        real = [e for e in evs if not e.negated]
        if sig.criterion == ROUTINE and real:
            routine_score += sig.weight
            routine_evidence.append(real[0])
    ignored = [e for evs in hits.values() for e in evs if e.negated]

    covered = sum(c.status == "covered" for c in criteria)
    found = sum(c.status != "missing" for c in criteria)
    total = len(criteria)
    words = sum(len(t.split()) for t in texts.values())
    strong_routine = routine_score >= ROUTINE_STRONG_AT
    filled = sum(bool(texts[f].strip()) for f in ("uncertainty", "novelty", "approach"))   # a text that only describes the business has nothing to judge
    uncertainty_covered = any(c.id == "uncertainty" and c.status == "covered" for c in criteria)
    claims = " ".join(texts[f] for f in ("uncertainty", "novelty", "approach"))
    share, counted = specificity(claims, config)
    hollow = counted >= MIN_CLAIM_WORDS and share < MIN_SPECIFIC and covered >= 1

    if gate.germany == "fail":
        verdict, headline = "not_eligible", "Not registered in Germany, so not eligible for the Forschungszulage."
    elif words < MIN_WORDS:
        verdict, headline = "needs_info", "Not enough detail to judge. Answer the questions below."
    elif hollow and not strong_routine:
        verdict, headline = "needs_info", "The R&D words are there, but the text says little about the project itself. Ask what is actually being built and tested."
    elif strong_routine and covered < total:
        verdict, headline = "unlikely", "Strong routine-work signals and the R&D criteria are not shown."
    elif covered == total and not strong_routine:
        verdict, headline = "likely_rd", f"Covers all {total} criteria and shows no strong routine-work signals."
    elif covered == total:
        verdict, headline = "borderline", f"Covers all {total} criteria, but also shows routine-work signals. Read the evidence."
    elif uncertainty_covered and covered >= 2 and routine_score == 0:
        verdict, headline = "likely_rd", f"Shows a technical uncertainty and covers {covered} of {total} criteria, with no routine-work signals. The third is only hinted at."
    elif found >= 2:
        verdict, headline = "borderline", f"Covers {covered} of {total} criteria clearly. Some are only hinted at."
    elif words >= MIN_WORDS and covered == 0 and found <= 1 and filled >= 2:
        verdict, headline = "unlikely", "No sign of an open technical question, new knowledge or a planned method."
    else:
        verdict, headline = "needs_info", "Few signals either way. Answer the questions below."

    return EligibilityResult(
        source="rules", verdict=verdict, headline=headline, gate=gate, criteria=criteria,
        routine_signals=routine_evidence, routine_score=routine_score, negated=ignored,
        requires_confirmation=verdict in ("unlikely", "not_eligible"),
        caveat=CAVEAT, config_version=config.version)
