"""Pure checks that decide whether an AI answer may be used. No AI in here, so they are easy to test and explain."""
import re
from collections import Counter

from ..drafting.template import PLACEHOLDER

# Words the AI may use even though the client did not write them.
ALLOWED_NAMES = {
    "BSFZ", "FZulG", "EUR", "SME", "KMU", "AI", "EU", "Germany", "German", "Europe", "European", "English",
    "Forschungszulage", "Forschungszulagengesetz", "Finanzamt", "Consultant",
}
_WORD = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß\-]+")
_NUMBER = re.compile(r"\d[\d.,]*\d|\d")
_GERMAN = set("der die das und ist nicht mit von zu den dem des ein eine einer für auf im sich auch bei wie wird werden wurde oder als nach aus ob dass".split())
_ENGLISH = set("the and is of to with for that are not this on be by as it or from which have has was were".split())

PLACEHOLDER_ONLY = re.compile(PLACEHOLDER.pattern)


def norm(text: str) -> str:
    """Lowercase, one space between words, and no quote marks or ellipsis at the ends."""
    text = re.sub(r"\s+", " ", text or "").strip().lower()
    return text.strip(" \"'“”„‚‘’«»…").removesuffix("...").removeprefix("...").strip(" \"'“”„‚‘’«»…")


def quote_found(quote: str, text: str) -> bool:
    """True if the quote appears word for word in the text (ignoring case, spacing and quote marks at its ends)."""
    q = norm(quote)
    return len(q) >= 8 and q in re.sub(r"\s+", " ", (text or "").lower())


def canon_number(token: str) -> str:
    """'14,000,000' and '14.000.000' both become '14000000'. '12,5' becomes '12.5'."""
    parts = re.split(r"[.,]", token)
    if len(parts) == 1:
        return token
    if all(len(p) == 3 for p in parts[1:]):
        return "".join(parts)
    return "".join(parts[:-1]) + "." + parts[-1]


def numbers(text: str) -> Counter:
    return Counter(canon_number(t) for t in _NUMBER.findall(text or ""))


def new_numbers(output: str, *sources: str) -> list[str]:
    """Numbers of two or more digits in the output that appear nowhere in the sources."""
    allowed = set()
    for s in sources:
        allowed |= set(numbers(s))
    return sorted(n for n in numbers(output) if len(n.replace(".", "")) >= 2 and n not in allowed)


def number_changes(source: str, output: str) -> list[str]:
    """For translations: every number must come back exactly as often as it went in."""
    a, b = numbers(source), numbers(output)
    return sorted(set((a - b) | (b - a)))


def new_names(output: str, *sources: str) -> list[str]:
    """Capitalised words (mid-sentence) and acronyms in the output that the sources never use."""
    seen = {w.lower() for s in sources for w in _WORD.findall(s or "")}
    allowed = {a.lower() for a in ALLOWED_NAMES}
    text = PLACEHOLDER_ONLY.sub(" ", output or "")
    found: set[str] = set()
    for sentence in re.split(r"(?<=[.!?:])\s+|\n+", text):
        words = _WORD.findall(sentence)
        for i, w in enumerate(words):
            if w.lower() in seen or w.lower() in allowed:
                continue
            if (w.isupper() and len(w) >= 2) or (i > 0 and w[0].isupper()):
                found.add(w)
    return sorted(found)


def _hits(text: str, vocab: set[str]) -> int:
    return sum(1 for w in re.findall(r"[a-zäöüß]+", (text or "").lower()) if w in vocab)


def looks_german(text: str) -> bool:
    words = len(re.findall(r"\w+", text or ""))
    return words < 6 or _hits(text, _GERMAN) > _hits(text, _ENGLISH)


def looks_english(text: str) -> bool:
    words = len(re.findall(r"\w+", text or ""))
    return words < 6 or _hits(text, _ENGLISH) >= _hits(text, _GERMAN)


def placeholders(text: str) -> list[str]:
    return [m.group(0) for m in PLACEHOLDER_ONLY.finditer(text or "")]


def untrusted(field: str, text: str) -> str:
    """Wraps client text so the model treats it as data. A closing tag typed by the client is defused."""
    safe = re.sub(r"<\s*/\s*client_text", "[/client_text", text or "", flags=re.IGNORECASE)
    safe = re.sub(r"<\s*client_text", "[client_text", safe, flags=re.IGNORECASE)
    return f'<client_text field="{field}">\n{safe}\n</client_text>'


_STOP = _ENGLISH | set("a an in at by we our will can may their its into than then also about over under between".split())


def overlap(a: str, b: str) -> float:
    """Share of content words two English texts have in common (0 = unrelated, 1 = identical vocabulary)."""
    def words(t: str) -> set[str]:
        return {w for w in re.findall(r"[a-z]{3,}", (t or "").lower()) if w not in _STOP}
    wa, wb = words(a), words(b)
    return len(wa & wb) / len(wa | wb) if (wa | wb) else 1.0
