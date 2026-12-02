"""Reads a document and suggests values for the intake form. Suggestions only: nothing reaches the form until a person accepts it.

Every suggestion must quote the document word for word. A number must appear in its quote, so the tool never invents a figure
and never does arithmetic on one. Text fields must be passages copied from the document, not paraphrases."""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict, Field

from .client import LLM, run_task
from .errors import OutputProblem
from .guards import numbers, quote_found, untrusted
from .prompts import EXTRACT_SYSTEM
from .schemas import parse

TEXT = {"company_name": (2, 200), "company_description": (5, 2000), "project_title": (3, 200), "problem": (10, 3000),
        "uncertainty": (10, 3000), "novelty": (10, 3000), "approach": (10, 3000)}
WHOLE = {"employees": (1, 10_000_000), "team_headcount": (1, 100_000), "project_start_year": (1990, 2100)}
YEAR_COST = re.compile(r"^year\.(\d{4})\.(personnel|contractors|depreciation)$")
LABELS = {
    "company_name": "Company name", "company_description": "What the company does", "employees": "Employees",
    "annual_revenue": "Annual revenue (EUR)", "registered_in_germany": "Registered in Germany", "project_title": "Project title",
    "problem": "The problem", "uncertainty": "What is technically uncertain", "novelty": "What is new", "approach": "How they work on it",
    "project_start_year": "Project started", "team_headcount": "People on the project", "time_share_percent": "Share of their time (%)",
}
COST_WORD = {"personnel": "Personnel costs", "contractors": "Contractor costs", "depreciation": "Depreciation"}
_MILLION = re.compile(r"\b(million|millionen|mio)\b", re.I)
_THOUSAND = re.compile(r"\b(thousand|tausend|tsd)\b|\d\s?k\b", re.I)


class RawSuggestion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    field: str = Field(max_length=60)
    value: str | int | float | bool
    quote: str = Field(min_length=1, max_length=1500)


class ExtractOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    suggestions: list[RawSuggestion] = Field(default=[], max_length=80)


class Suggestion(BaseModel):
    field: str
    label: str
    value: str
    quote: str


@dataclass
class ExtractResult:
    suggestions: list[Suggestion]
    dropped: int


def label_for(field: str) -> str:
    m = YEAR_COST.match(field)
    return f"{COST_WORD[m.group(2)]} {m.group(1)}" if m else LABELS[field]


def _decimal(value) -> Decimal | None:
    try:
        d = Decimal(str(value).strip().replace(",", ""))
        return d if d.is_finite() else None
    except InvalidOperation:
        return None


def number_in_quote(value: Decimal, quote: str, scaled: bool = False) -> bool:
    """True if the number is written in the quote. For money, '14 million' and '280k' count as 14000000 and 280000."""
    found = [Decimal(n) for n in numbers(quote)]
    if value in found:
        return True
    if scaled:
        for pattern, factor in ((_MILLION, 1_000_000), (_THOUSAND, 1_000)):
            if pattern.search(quote) and any(n * factor == value for n in found):
                return True
    return False


def _plain(d: Decimal) -> str:
    return format(d.normalize(), "f")


def check(raw: RawSuggestion, document: str) -> tuple[Suggestion | None, str]:
    """Returns the suggestion, or None and the reason it was refused."""
    f, quote = raw.field.strip(), raw.quote.strip()
    if not (f in TEXT or f in WHOLE or f in ("annual_revenue", "time_share_percent", "registered_in_germany") or YEAR_COST.match(f)):
        return None, f'"{f}" is not a field of the form'
    year = YEAR_COST.match(f)
    if year and not 1990 <= int(year.group(1)) <= 2100:
        return None, f"{f}: not a sensible year"
    if not quote_found(quote, document):
        return None, f'the quote "{quote[:60]}" is not in the document word for word'

    value = raw.value
    if f in TEXT:
        low, high = TEXT[f]
        text = str(value).strip()
        if not low <= len(text) <= high:
            return None, f"{f}: the passage must be between {low} and {high} characters"
        if not quote_found(text, document):
            return None, f"{f}: the value must be copied from the document word for word, not rewritten"
        return Suggestion(field=f, label=label_for(f), value=text, quote=quote), ""
    if f == "registered_in_germany":
        yes = str(value).strip().lower() in ("yes", "true", "ja")
        no = str(value).strip().lower() in ("no", "false", "nein")
        if not (yes or no):
            return None, f"{f}: use yes or no"
        return Suggestion(field=f, label=label_for(f), value="yes" if yes else "no", quote=quote), ""

    number = _decimal(value)
    if number is None or number < 0:
        return None, f"{f}: the value is not a number"
    money = f == "annual_revenue" or bool(year)
    if f in WHOLE:
        low, high = WHOLE[f]
        if number != number.to_integral_value() or not low <= number <= high:
            return None, f"{f}: not a sensible whole number"
    if f == "time_share_percent" and not 0 < number <= 100:
        return None, f"{f}: must be above 0 and up to 100"
    if not number_in_quote(number, quote, scaled=money):
        return None, f"{f}: the number {_plain(number)} is not written in the quote, so it was not taken"
    return Suggestion(field=f, label=label_for(f), value=_plain(number), quote=quote), ""


def build_prompt(document: str) -> str:
    return "Read this document and list what it says for the fields.\n\n" + untrusted("document", document)


def _validate(data: dict, document: str) -> ExtractResult:
    out: ExtractOut = parse(ExtractOut, data)
    kept: dict[str, Suggestion] = {}
    reasons: list[str] = []
    dropped = 0
    for raw in out.suggestions:
        suggestion, why = check(raw, document)
        if suggestion is None:
            dropped += 1
            reasons.append(why)
        elif suggestion.field in kept:
            dropped += 1                                  # one entry per field: the first wins
        else:
            kept[suggestion.field] = suggestion
    if out.suggestions and not kept:                      # everything was refused: tell the model why and let it try once more
        raise OutputProblem(reasons[:6])
    return ExtractResult(suggestions=list(kept.values()), dropped=dropped)


def suggest(llm: LLM, document: str) -> ExtractResult:
    return run_task(llm, task="extract", system=EXTRACT_SYSTEM, user=build_prompt(document), max_tokens=3000,
                    validate=lambda data: _validate(data, document))
