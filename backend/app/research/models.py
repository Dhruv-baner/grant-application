from typing import Literal, Optional

from pydantic import BaseModel

Tag = Literal["GERMANY", "NETHERLANDS", "EMPLOYEES", "GROUP", "RD", "NONE", "OTHER"]
TAGS = ("GERMANY", "NETHERLANDS", "EMPLOYEES", "GROUP", "RD", "NONE")
Decision = Literal["accepted", "rejected", "undecided"]


class Citation(BaseModel):
    url: str
    title: str = ""
    cited_text: str = ""          # the passage as the search API quotes it from the page, not written by the model


class Finding(BaseModel):
    tag: Tag
    value: Optional[str] = None
    claim: str
    sources: list[Citation]


class Flag(BaseModel):
    code: str
    severity: Literal["check", "info"]
    message: str


class Parsed(BaseModel):
    queries: list[str] = []
    findings: list[Finding] = []
    dropped: int = 0
    errors: list[str] = []
