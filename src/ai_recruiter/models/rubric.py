"""Per-criterion scoring artifacts: evidence, score, summary."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Evidence(BaseModel):
    """A verbatim quote from the resume backing a scoring claim.

    The pipeline rejects responses whose `quote` field is not a substring of
    the source resume — kills the most common hallucination class.
    """

    model_config = ConfigDict(extra="forbid")

    quote: str = Field(min_length=1, max_length=600)
    relevance: str = Field(min_length=1, max_length=400)


class CriterionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion: str
    score: float = Field(ge=0.0, le=10.0)  # 0-10 scale
    rationale: str
    evidence: list[Evidence] = Field(default_factory=list)
    weight: float = 1.0

    @property
    def weighted(self) -> float:
        return self.score * self.weight


class RubricResult(BaseModel):
    """Aggregate of all criterion scores for one (applicant, role) pair."""

    model_config = ConfigDict(extra="forbid")

    applicant_id: str
    role_id: str
    criterion_scores: list[CriterionScore]
    overall_score: float = Field(ge=0.0, le=10.0)
    summary: str
    strengths: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)

    def weighted_total(self) -> float:
        if not self.criterion_scores:
            return 0.0
        total_weight = sum(c.weight for c in self.criterion_scores) or 1.0
        return sum(c.weighted for c in self.criterion_scores) / total_weight

    def weakest_criteria(self, k: int = 2) -> list[CriterionScore]:
        return sorted(self.criterion_scores, key=lambda c: c.score)[:k]
