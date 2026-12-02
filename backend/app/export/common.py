"""What both file builders share. They read the saved draft, never recalculate anything."""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..drafting.german import MARK_DE, SUBTITLE_DE, de_num
from ..drafting.models import Draft
from ..eligibility.models import EligibilityResult

PLACEHOLDER = re.compile(r"(\[Consultant to confirm: [^\]]+\])")
KNOWN_LABELS = ("Open technical question", "What is new", "Project goal", "About the company",
                "Offene technische Frage", "Neuheit", "Projektziel", "Über das Unternehmen")
LABEL = re.compile(r"^(" + "|".join(KNOWN_LABELS) + r"):\s+([\s\S]*)$")
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")

RATING_LABEL = {"strong": "Strong", "needs_review": "Needs review", "weak": "Weak"}
CRITERION_LABEL = {"covered": "Covered", "weak": "Hinted at", "missing": "Missing"}
MARK_DRAFT = "DRAFT, not yet reviewed"
MARK_REVIEW = "REVIEW COPY with internal notes. Not for the client."


LABELS = {
    "en": {"year": "Year", "personnel": "Personnel", "contractors": "Contractors", "counted": "Counted at 70%",
           "depreciation": "Depreciation", "eligible": "Eligible", "credit": "Credit at {rate}%", "total": "Total",
           "capped": "capped", "note": "Figures come from the cost engine and are indicative.", "page": "Page",
           "footer": "Enquiry {id}, version {v}", "subtitle": "Application for BSFZ certification (Forschungszulage)"},
    "de": {"year": "Jahr", "personnel": "Personal", "contractors": "Aufträge", "counted": "Anrechenbar (70 %)",
           "depreciation": "Abschreibung", "eligible": "Förderfähig", "credit": "Zulage bei {rate} %", "total": "Summe",
           "capped": "gedeckelt", "note": "Die Zahlen stammen aus dem Kostenrechner und sind indikativ.", "page": "Seite",
           "footer": "Anfrage {id}, Version {v}", "subtitle": SUBTITLE_DE},
}


def clean(text: str) -> str:
    """Removes characters that are not allowed in Word or PDF text."""
    return _ILLEGAL.sub("", text or "")


def paragraphs(text: str) -> list[tuple[str | None, str]]:
    """Splits text into (label, body) pairs. A leading 'Open technical question:' becomes a label."""
    out = []
    for p in re.split(r"\n{2,}", clean(text)):
        p = p.strip()
        if not p:
            continue
        m = LABEL.match(p)
        out.append((m.group(1), m.group(2)) if m else (None, p))
    return out


def segments(text: str) -> list[tuple[str, bool]]:
    """Splits text into (piece, is_placeholder) so placeholders can be highlighted."""
    return [(piece, bool(PLACEHOLDER.fullmatch(piece))) for piece in PLACEHOLDER.split(text) if piece]


def _evidence_lines(criterion) -> list[str]:
    """Up to two quotes. A sentence that matched two signals is only quoted once."""
    seen, lines = set(), []
    for x in criterion.evidence:
        if x.sentence in seen:
            continue
        seen.add(x.sentence)
        lines.append(f'"{x.sentence}" (in {x.field})')
    return lines[:2]


@dataclass
class ExportContext:
    company: str
    enquiry_id: int
    version: int
    latest_version: int
    status: str
    draft: Draft
    eligibility: EligibilityResult
    include_review: bool = False
    generated: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def lang(self) -> str:
        return self.draft.language

    def t(self, key: str, **fmt) -> str:
        return LABELS[self.lang][key].format(**fmt)

    def money(self, x) -> str:
        """Euro amounts the way the reader expects: €1,234.00 in English, 1.234,00 € in German."""
        return f"{de_num(x)} €" if self.lang == "de" else f"€{x:,.2f}"

    def rate_text(self, rate) -> str:
        return f"{(rate * 100).normalize():f}"

    @property
    def mark(self) -> str | None:
        """Text printed at the top of every page, or None for a reviewed, current draft."""
        if self.include_review:
            return MARK_REVIEW
        reviewed = self.version == self.latest_version and self.status in ("reviewed", "sent")
        return None if reviewed else (MARK_DE if self.lang == "de" else MARK_DRAFT)

    @property
    def footer(self) -> str:
        date = f"{self.generated:%d.%m.%Y}" if self.lang == "de" else f"{self.generated:%d %b %Y}"
        return f"{clean(self.company)}, {self.t('footer', id=self.enquiry_id, v=self.version)}, {date}"

    @property
    def subtitle(self) -> str:
        return self.t("subtitle")

    def review(self) -> dict:
        """Internal material for the review copy, in one shape for both builders."""
        d, e = self.draft, self.eligibility
        sections = [(s.heading, s) for s in d.sections] + [(d.costs.heading, d.costs)]
        return {
            "ratings": [(h, RATING_LABEL[s.rating.level], s.rating.reason) for h, s in sections],
            "warnings": [n.text for n in d.notes if n.severity == "warning"],
            "checks": [n.text for n in d.notes if n.severity == "check"],
            "info": [n.text for n in d.notes if n.severity == "info"],
            "headline": e.headline,
            "gate": None if e.gate.germany == "pass" else e.gate.message,
            "criteria": [(c.label, CRITERION_LABEL[c.status], _evidence_lines(c), c.question) for c in e.criteria],
            "routine": [f'"{x.phrase}" in {x.field}: {x.sentence}' for x in e.routine_signals[:4]],
            "caveat": e.caveat,
        }


_FOLD = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}


def export_filename(company: str, version: int, fmt: str, review: bool = False) -> str:
    """Plain ASCII, safe on every system, whatever the company is called."""
    text = "".join(_FOLD.get(ch, ch) for ch in company)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")[:60].strip("-") or "enquiry"
    return f"BSFZ-draft_{slug}_v{version}{'_review-copy' if review else ''}.{fmt}"
