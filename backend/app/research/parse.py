"""Turns the search API's reply into findings. Pure functions, tested without the network.

A finding is a paragraph the model wrote that carries at least one citation from a search result. The quoted passage
and the link come from the API, not from the model. A claim with no citation is dropped. That is the whole rule."""
import re
from typing import Any

from ..ai.guards import canon_number
from .models import TAGS, Citation, Finding, Flag, Parsed

MAX_FINDINGS, MAX_SOURCES = 12, 3
_TAG = re.compile(r"\[([A-Z][A-Z_]{1,11})(?:\s*=\s*([^\]]{1,40}))?\]\s*")
TAG_WITHIN = 80          # a tag counts if it appears in the first characters of a line


def _get(obj: Any, name: str, default=None):
    """Blocks arrive as SDK objects in production and as plain dicts in tests."""
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def parse_blocks(blocks: list) -> Parsed:
    out = Parsed()
    seen_urls: set[str] = set()
    segments: list[tuple[str, list]] = []

    for b in blocks:
        kind = _get(b, "type")
        if kind == "server_tool_use" and _get(b, "name") == "web_search":
            q = (_get(_get(b, "input", {}), "query", "") or "").strip()
            if q:
                out.queries.append(q[:200])
        elif kind == "web_search_tool_result":
            content = _get(b, "content")
            if isinstance(content, list):
                seen_urls |= {_get(r, "url") for r in content if _get(r, "url")}
            elif content is not None and _get(content, "type") == "web_search_tool_result_error":
                out.errors.append(f"Search failed: {_get(content, 'error_code', 'unknown error')}.")
        elif kind == "text":
            segments.append((_get(b, "text", "") or "", list(_get(b, "citations", None) or [])))

    full = "".join(t for t, _ in segments)
    spans, pos = [], 0
    for text, cites in segments:
        spans.append((pos, pos + len(text), cites))
        pos += len(text)

    offset = 0
    for line in full.split("\n"):
        start, end = offset, offset + len(line)
        offset = end + 1
        if not line.strip():
            continue
        cites = [c for (s, e, cs) in spans if s < end and e > start for c in cs]
        m = _TAG.search(line[:TAG_WITHIN + 20])
        m = m if m and m.start() <= TAG_WITHIN else None
        tag = m.group(1) if m else None
        if m and tag not in TAGS:
            tag = "OTHER"
        if not m and not cites:
            continue                                       # chatter between searches
        tag = tag or "OTHER"
        value = (m.group(2).strip() if m and m.group(2) else None)
        claim = line[m.end():].strip() if m else line.strip()
        if tag == "NONE":
            out.findings.append(Finding(tag="NONE", claim=claim or "Nothing found.", sources=[]))
            continue
        kept, seen = [], set()
        for c in cites:
            url = _get(c, "url")
            if not url or (seen_urls and url not in seen_urls) or (url, _get(c, "cited_text")) in seen:
                continue
            seen.add((url, _get(c, "cited_text")))
            kept.append(Citation(url=url[:500], title=(_get(c, "title", "") or "")[:200], cited_text=(_get(c, "cited_text", "") or "")[:400]))
        if not kept or not claim:
            out.dropped += 1                               # cited or dropped
            continue
        if tag == "EMPLOYEES":
            digits = re.search(r"\d[\d.,]*", value or "")
            value = canon_number(digits.group(0)).split(".")[0] if digits else None
        out.findings.append(Finding(tag=tag, value=value, claim=claim[:400], sources=kept[:MAX_SOURCES]))
        if len(out.findings) >= MAX_FINDINGS:
            break
    return out


def flags_for(employees: int, registered_in_germany, findings: list[Finding]) -> list[Flag]:
    """Things to check, derived from findings the consultant has not rejected. Notes only: nothing here changes a figure."""
    flags: list[Flag] = []
    for f in findings:
        if f.tag == "EMPLOYEES" and f.value and f.value.isdigit():
            n = int(f.value)
            if n >= 250 > employees:
                flags.append(Flag(code="SIZE_SME", severity="check", message=(
                    f"A source says about {n} employees, but the form says {employees}. At 250 or more the company is not an SME, "
                    f"and the rate falls from 35% to 25%.")))
            elif employees and abs(n - employees) / employees > 0.3:
                flags.append(Flag(code="SIZE_DIFFERS", severity="check",
                                  message=f"A source says about {n} employees, but the form says {employees}. Confirm the number with the client."))
        elif f.tag == "GROUP":
            flags.append(Flag(code="LINKED", severity="check", message=(
                "A parent, subsidiary or linked company was found. The full SME test looks at linked companies, so the SME status may not hold.")))
        elif f.tag == "NETHERLANDS":
            flags.append(Flag(code="NL_PRESENCE", severity="check", message=(
                "A source shows a presence in the Netherlands. The Dutch WBSO scheme may apply as well. See the schemes comparison.")))
        elif f.tag == "GERMANY" and registered_in_germany is False:
            flags.append(Flag(code="GERMAN_PRESENCE", severity="check", message=(
                "A source shows a presence in Germany, but the form says the company is not registered in Germany. Confirm which is right.")))
        elif f.tag == "NONE":
            flags.append(Flag(code="NOTHING_FOUND", severity="info", message=(
                "Nothing was found online. That is normal for a small or new company and says nothing about the project.")))
    return flags
