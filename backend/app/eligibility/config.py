"""Loads and validates signals.yaml. A bad edit fails loudly with a readable message."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

DEFAULT_PATH = Path(__file__).with_name("signals.yaml")
ROUTINE = "routine"


class CriterionConfig(BaseModel):
    label: str
    primary_field: Literal["problem", "uncertainty", "novelty", "approach"]
    question: str


class Signal(BaseModel):
    id: str
    criterion: str
    weight: int = Field(ge=1, le=3)
    phrases: list[str] = Field(min_length=1)

    @field_validator("phrases")
    @classmethod
    def no_blank_phrases(cls, v: list[str]) -> list[str]:
        cleaned = [p.strip() for p in v]
        if any(len(p.lstrip("*")) < 3 for p in cleaned):
            raise ValueError("every phrase needs at least 3 characters")
        return cleaned


class SignalConfig(BaseModel):
    version: str
    criteria: dict[str, CriterionConfig]
    signals: list[Signal]

    @model_validator(mode="after")
    def check_consistency(self) -> "SignalConfig":
        if ROUTINE in self.criteria:
            raise ValueError(f"'{ROUTINE}' is reserved and cannot be a criterion")
        ids = [s.id for s in self.signals]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate signal ids: {sorted(dupes)}")
        for s in self.signals:
            if s.criterion != ROUTINE and s.criterion not in self.criteria:
                raise ValueError(f"signal '{s.id}' uses unknown criterion '{s.criterion}'")
        return self


class ConfigError(ValueError):
    pass


def load_config(path: Path | str | None = None) -> SignalConfig:
    path = Path(path) if path else DEFAULT_PATH
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return SignalConfig.model_validate(raw)
    except (OSError, yaml.YAMLError) as err:
        raise ConfigError(f"Cannot read {path.name}: {err}") from err
    except ValidationError as err:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in err.errors())
        raise ConfigError(f"{path.name} is not valid: {problems}") from err


@lru_cache(maxsize=1)
def default_config() -> SignalConfig:
    return load_config()
