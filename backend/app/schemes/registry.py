"""Funding schemes as configuration. Adding a scheme means adding a YAML file, not changing code.
Every fact names its source and the date it was checked, so a figure can always be traced."""
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

DATA = Path(__file__).with_name("data")
COMPARE_KEYS = ["Kind of benefit", "Rate", "Limit", "Who decides", "How to apply", "Timing"]


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["brief", "official"]
    title: str
    url: Optional[str] = None
    checked: date

    @model_validator(mode="after")
    def official_needs_a_link(self) -> "Source":
        if self.kind == "official" and not (self.url or "").startswith("https://"):
            raise ValueError(f"official source '{self.id}' needs an https link")
        return self


class Fact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    value: str
    source: str


class Scheme(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    country: str
    summary: str
    status_note: str
    facts: list[Fact]
    criteria: list[str]
    to_verify: list[str]
    sources: list[Source]

    @model_validator(mode="after")
    def consistent(self) -> "Scheme":
        ids = {s.id for s in self.sources}
        if len(ids) != len(self.sources):
            raise ValueError("duplicate source ids")
        for f in self.facts:
            if f.source not in ids:
                raise ValueError(f"fact '{f.key}' cites an unknown source '{f.source}'")
        missing = [k for k in COMPARE_KEYS if k not in {f.key for f in self.facts}]
        if missing:
            raise ValueError(f"missing facts needed for the comparison: {missing}")
        return self

    def fact(self, key: str) -> Fact:
        return next(f for f in self.facts if f.key == key)


class RegistryError(ValueError):
    pass


def load_registry(folder: Path | None = None) -> list[Scheme]:
    folder = folder or DATA
    schemes = []
    for path in sorted(folder.glob("*.yaml")):
        try:
            schemes.append(Scheme.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))))
        except (yaml.YAMLError, ValidationError) as err:
            raise RegistryError(f"{path.name} is not valid: {str(err)[:400]}") from err
    ids = [s.id for s in schemes]
    if len(set(ids)) != len(ids):
        raise RegistryError("Two scheme files use the same id.")
    return schemes


@lru_cache(maxsize=1)
def registry() -> tuple[Scheme, ...]:
    return tuple(load_registry())


def scheme(scheme_id: str) -> Scheme:
    return next(s for s in registry() if s.id == scheme_id)


def comparison(schemes: list[Scheme] | None = None) -> dict:
    """Side by side, one row per aspect. Every cell carries the id of the source it came from."""
    schemes = list(schemes or registry())
    return {
        "schemes": [{"id": s.id, "name": s.name} for s in schemes],
        "rows": [{"aspect": k, "cells": [{"scheme": s.id, "value": s.fact(k).value, "source": s.fact(k).source} for s in schemes]}
                 for k in COMPARE_KEYS],
    }
