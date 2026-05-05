"""Role schema. Defines the target job + rubric used for evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class HardFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    must_have_skills: list[str] = Field(default_factory=list)
    min_years_experience: float | None = None
    allowed_locations: list[str] = Field(default_factory=list)  # empty == any
    allowed_visa_status: list[str] = Field(default_factory=list)  # empty == any


class RubricCriterion(BaseModel):
    """A single dimension we score on, e.g. 'skill_match' or 'trajectory'."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    weight: float = 1.0
    scorer: str  # registry key — see scoring.base.SCORER_REGISTRY


class Role(BaseModel):
    """A role definition. Loaded from YAML, used to drive the whole pipeline."""

    model_config = ConfigDict(extra="forbid")

    org_id: str
    role_id: str
    title: str
    seniority: str | None = None  # junior, mid, senior, staff, principal
    department: str | None = None
    description: str
    responsibilities: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    hard_filter: HardFilter = Field(default_factory=HardFilter)
    rubric: list[RubricCriterion]
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_rubric(self) -> Role:
        if not self.rubric:
            raise ValueError("role rubric must contain at least one criterion")
        names = [c.name for c in self.rubric]
        if len(set(names)) != len(names):
            raise ValueError("rubric criterion names must be unique")
        return self

    @classmethod
    def from_yaml(cls, path: Path | str, *, org_id: str | None = None) -> Role:
        data = yaml.safe_load(Path(path).read_text())
        if org_id and "org_id" not in data:
            data["org_id"] = org_id
        return cls.model_validate(data)
