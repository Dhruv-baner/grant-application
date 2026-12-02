"""German version of a draft.

What the AI translates: only the client's own sentences and the draft's bullets, in small labelled items.
What the AI never touches: headings, labels, the cost section and every number. Those come from code.
Placeholders and the company name are swapped for tokens before translation and must come back exactly.
A second call translates the German back to English so a consultant who does not read German can check it."""
import logging
import re
from collections import Counter
from dataclasses import dataclass

from ..drafting.german import (ACTIVITIES_INTRO_DE, ACTIVITIES_INTROS_EN, HEADINGS_DE, LABELS_DE, costs_text_de)
from ..drafting.models import CostSection, Draft, Note
from ..drafting.template import PLACEHOLDER, refresh_placeholder_note
from ..engine.models import CalcResult
from ..export.common import paragraphs
from ..intake import Intake
from .client import LLM, run_task
from .errors import AIError, AIRejected, OutputProblem
from .guards import looks_english, looks_german, number_changes, overlap, untrusted
from .prompts import BACK_TRANSLATE_SYSTEM, TRANSLATE_SYSTEM
from .schemas import BackOut, TranslateOut, parse

log = logging.getLogger("ai")
TOKEN = re.compile(r"⟦[A-Za-z_]+⟧")
ENGLISH_LANGUAGE_NOTE = "This draft is in English."
# Untuned guesses, to be calibrated on real translations (the scores are logged). Below the first, the German is thrown away.
UNRELATED_BELOW = 0.20
DIFFERENT_BELOW = 0.40
MIN_WORDS_TO_SCORE = 8


class Protector:
    """Swaps placeholders and the company name for tokens (letters only, so number checks stay clean)."""

    def __init__(self, company: str):
        self.company, self.map, self._count = company, {}, 0

    def _token(self, i: int) -> str:
        name, n = "", i
        while True:
            name = chr(ord("a") + n % 26) + name
            n = n // 26 - 1
            if n < 0:
                return f"⟦PH_{name}⟧"

    def protect(self, text: str) -> str:
        def swap(m):
            tok = self._token(self._count)
            self._count += 1
            self.map[tok] = m.group(0)
            return tok
        text = PLACEHOLDER.sub(swap, text)
        if len(self.company) >= 3:
            self.map.setdefault("⟦CO⟧", self.company)
            text = text.replace(self.company, "⟦CO⟧")
        return text

    def restore(self, text: str) -> str:
        for tok, original in self.map.items():
            text = text.replace(tok, original)
        return text


@dataclass
class TranslationResult:
    draft: Draft
    warnings: list[str]


def _items(draft: Draft, protector: Protector):
    """The sentences to translate, each with an id. Also the plan for putting the German back together."""
    items: dict[str, str] = {}
    plan: dict[str, dict] = {}
    if not draft.title_is_placeholder:
        items["title"] = protector.protect(draft.title)
    for s in draft.sections:
        paras = []
        for i, (label, body) in enumerate(paragraphs(s.text)):
            if s.id == "activities" and body.strip() in ACTIVITIES_INTROS_EN:
                paras.append((label, None, ACTIVITIES_INTRO_DE))
            else:
                items[f"{s.id}.p{i}"] = protector.protect(body)
                paras.append((label, f"{s.id}.p{i}", None))
        bullets = []
        for j, b in enumerate(s.bullets):
            items[f"{s.id}.b{j}"] = protector.protect(b)
            bullets.append(f"{s.id}.b{j}")
        plan[s.id] = {"paras": paras, "bullets": bullets}
    return items, plan


def _prompt(items: dict[str, str], intro: str) -> str:
    blocks = [f'<item id="{k}">\n{untrusted("text", v)}\n</item>' for k, v in items.items()]
    return intro + "\n\n" + "\n\n".join(blocks)


def _check_items(expected: dict[str, str], got: dict[str, str], *, german: bool) -> list[str]:
    problems = []
    if set(got) != set(expected):
        missing, extra = sorted(set(expected) - set(got)), sorted(set(got) - set(expected))
        problems.append(f"Return exactly the ids you were given. Missing: {missing}. Unexpected: {extra}.")
        return problems
    for k, src in expected.items():
        out = got[k]
        if Counter(TOKEN.findall(src)) != Counter(TOKEN.findall(out)):
            problems.append(f"Item {k}: the ⟦...⟧ tokens must be kept exactly as they are, each the same number of times.")
        changed = number_changes(TOKEN.sub(" ", src), TOKEN.sub(" ", out))
        if changed:
            problems.append(f"Item {k}: numbers changed {changed}. Keep every number exactly as written.")
        if german and not looks_german(TOKEN.sub(" ", out)):
            problems.append(f"Item {k}: this is not German.")
        if not german and not looks_english(TOKEN.sub(" ", out)):
            problems.append(f"Item {k}: this is not English.")
        if len(src) >= 30 and not (0.4 <= len(out) / len(src) <= 3.0):
            problems.append(f"Item {k}: the length differs too much from the original, so something was added or dropped.")
    return problems


def _translate(llm: LLM, items: dict[str, str]) -> dict[str, str]:
    def validate(data):
        out: TranslateOut = parse(TranslateOut, data)
        got = {i.id: i.de.strip() for i in out.items}
        problems = _check_items(items, got, german=True)
        if problems:
            raise OutputProblem(problems[:8])
        return got
    return run_task(llm, task="translate", system=TRANSLATE_SYSTEM,
                    user=_prompt(items, "Translate these items into German."), max_tokens=6000, validate=validate)


def _back(llm: LLM, german: dict[str, str]) -> dict[str, str]:
    def validate(data):
        out: BackOut = parse(BackOut, data)
        got = {i.id: i.en.strip() for i in out.items}
        problems = _check_items(german, got, german=False)
        if problems:
            raise OutputProblem(problems[:8])
        return got
    return run_task(llm, task="translate", system=BACK_TRANSLATE_SYSTEM,
                    user=_prompt(german, "Translate these German items back into English."), max_tokens=6000, validate=validate)


def _assemble(plan: dict, texts: dict[str, str], *, german: bool) -> dict[str, tuple[str, list[str]]]:
    """Puts translated items back into sections: (text, bullets) per section id."""
    out = {}
    for sid, p in plan.items():
        paras = []
        for label, item_id, fixed in p["paras"]:
            body = fixed if fixed is not None else texts[item_id]
            if label and german:
                paras.append(f"{LABELS_DE[label]}: {body}")
            elif label:
                paras.append(f"{label}: {body}")
            else:
                paras.append(body)
        out[sid] = ("\n\n".join(paras), [texts[b] for b in p["bullets"]])
    return out


def translate_draft(llm: LLM, draft: Draft, intake: Intake, calc: CalcResult) -> TranslationResult:
    protector = Protector(intake.company_name)
    items, plan = _items(draft, protector)
    german = _translate(llm, items)                       # raises AIRejected / AIFailed: no German version is made

    warnings: list[str] = []
    back: dict[str, str] = {}
    try:
        english = _back(llm, german)
        scores = {k: overlap(TOKEN.sub(" ", items[k]), TOKEN.sub(" ", english[k])) for k in items if len(items[k].split()) >= MIN_WORDS_TO_SCORE}
        log.info("back-translation overlap scores: %s", {k: round(v, 2) for k, v in scores.items()})
        unrelated = sorted(k for k, v in scores.items() if v < UNRELATED_BELOW)
        if unrelated:
            raise AIRejected("The German does not match the English original, so it was discarded.",
                             [f"{k}: the back-translation shares almost nothing with the original." for k in unrelated])
        for k in sorted(k for k, v in scores.items() if v < DIFFERENT_BELOW):
            warnings.append(f"The back-translation of {k.split('.')[0]} differs a lot from the English original. Check that part of the German carefully.")
        parts = _assemble(plan, {k: protector.restore(v) for k, v in english.items()}, german=False)
        back = {sid: "\n\n".join(filter(None, [text] + [f"- {b}" for b in bullets])) for sid, (text, bullets) in parts.items()}
        if "title" in english:
            back["title"] = protector.restore(english["title"])
    except AIRejected as err:
        if err.reasons and all("shares almost nothing" in r for r in err.reasons):
            raise
        warnings.append(f"The back-translation to English is not available ({err.message}). Have a German speaker check the text.")
    except AIError as err:
        warnings.append(f"The back-translation to English is not available ({err.message}). Have a German speaker check the text.")

    restored = {k: protector.restore(v) for k, v in german.items()}
    assembled = _assemble(plan, restored, german=True)

    new = draft.model_copy(deep=True)
    new.source, new.language, new.back_translation = "ai", "de", back
    new.title = (restored["title"] if "title" in restored
                 else f"F&E-Projekt bei {intake.company_name} [Consultant to confirm: project title]")
    for s in new.sections:
        s.heading = HEADINGS_DE[s.id]
        s.text, s.bullets = assembled[s.id]
        s.placeholders = PLACEHOLDER.findall(s.text + "\n" + "\n".join(s.bullets))
        s.edited = False
    new.costs = CostSection(**{**draft.costs.model_dump(), "heading": HEADINGS_DE["costs"], "text": costs_text_de(calc, intake)})
    new.notes = [n for n in new.notes if not n.text.startswith(ENGLISH_LANGUAGE_NOTE) and n.origin != "ai"]
    new.notes.append(Note(severity="warning", origin="ai", text=(
        "German version created by AI translation. Have a German speaker check it before it is sent. The headings, labels and "
        "cost section are fixed German terms written by the developer and also need a native check.")))
    new.notes.append(Note(severity="info", origin="ai", text=(
        "Under each section, the English back-translation shows what the German says, to help you check it."
        if back else "No back-translation was made, so the German could not be cross-checked.")))
    for w in warnings:
        new.notes.append(Note(severity="check", origin="ai", text=w))
    refresh_placeholder_note(new)
    return TranslationResult(draft=new, warnings=warnings)
