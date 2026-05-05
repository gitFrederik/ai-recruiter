"""Final hiring recommendation derived from an Evaluation."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Recommendation(StrEnum):
    strong_hire = "strong_hire"
    hire = "hire"
    consider = "consider"
    pass_ = "pass"


class CandidateRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicant_id: str
    name: str
    rank: int
    recommendation: Recommendation
    rationale: str
    risks: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    """The "we recommend hiring X" artifact. Surfaced to recruiters."""

    model_config = ConfigDict(extra="forbid")

    org_id: str
    decision_id: str
    evaluation_id: str
    role_id: str
    recommendations: list[CandidateRecommendation]
    bias_flagged: list[str] = Field(default_factory=list)
    summary: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def top_pick(self) -> CandidateRecommendation | None:
        return self.recommendations[0] if self.recommendations else None
