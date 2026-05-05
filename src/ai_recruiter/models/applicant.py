"""Canonical applicant schema. All parsers normalize into this shape."""

from __future__ import annotations

from datetime import date
from hashlib import sha256
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Education(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution: str
    degree: str | None = None
    field_of_study: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    gpa: float | None = None
    notes: str | None = None


class Employment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: str
    title: str
    start_date: date | None = None
    end_date: date | None = None  # None == present
    location: str | None = None
    description: str | None = None
    achievements: list[str] = Field(default_factory=list)

    @property
    def is_current(self) -> bool:
        return self.end_date is None


class Achievement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    impact: str | None = None  # quantified outcome if available
    year: int | None = None


class EmploymentGap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    months: int
    reason: str | None = None


class Applicant(BaseModel):
    """Canonical applicant. Source-of-truth for downstream pipeline stages."""

    model_config = ConfigDict(extra="forbid")

    org_id: str
    applicant_id: str
    name: str
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    visa_status: str | None = None
    years_experience: float | None = None
    skills: list[str] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    employment: list[Employment] = Field(default_factory=list)
    achievements: list[Achievement] = Field(default_factory=list)
    employment_gaps: list[EmploymentGap] = Field(default_factory=list)
    raw_text: str = ""
    source: str = "upload"  # upload | greenhouse | lever | workable | ...
    metadata: dict[str, Any] = Field(default_factory=dict)

    def content_hash(self) -> str:
        """Stable hash of the resume's identifying content. Drives caching."""
        payload = f"{self.name}|{self.email}|{self.raw_text}".encode()
        return sha256(payload).hexdigest()[:16]
