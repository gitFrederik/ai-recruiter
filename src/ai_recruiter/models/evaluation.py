"""Top-level evaluation: a job that ranks N applicants for a role."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .rubric import RubricResult


class EvaluationStatus(StrEnum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class HardFilterOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicant_id: str
    passed: bool
    reasons: list[str] = Field(default_factory=list)  # populated when passed=False


class PairwiseMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    a_id: str
    b_id: str
    winner_id: str  # a_id, b_id, or "tie"
    rationale: str


class TournamentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matches: list[PairwiseMatch]
    bt_strengths: dict[str, float]  # applicant_id -> Bradley-Terry strength
    ranking: list[str]  # applicant_ids ordered best→worst


class BiasReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kendall_tau: float
    rank_deltas: dict[str, int]  # applicant_id -> (redacted_rank - original_rank)
    score_deltas: dict[str, float]  # applicant_id -> (redacted_score - original_score)
    flagged_applicants: list[str] = Field(default_factory=list)
    notes: str = ""


class CandidateOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicant_id: str
    name: str
    rubric: RubricResult
    rank: int
    bt_strength: float | None = None
    interview_questions: list[str] = Field(default_factory=list)


class CostBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    usd: float = 0.0
    by_model: dict[str, dict[str, float]] = Field(default_factory=dict)


class Evaluation(BaseModel):
    """End-to-end evaluation record. One per pipeline run."""

    model_config = ConfigDict(extra="forbid")

    org_id: str
    evaluation_id: str
    role_id: str
    status: EvaluationStatus = EvaluationStatus.pending
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    hard_filter: list[HardFilterOutcome] = Field(default_factory=list)
    rubric_results: list[RubricResult] = Field(default_factory=list)
    tournament: TournamentResult | None = None
    bias_report: BiasReport | None = None
    finalists: list[CandidateOutcome] = Field(default_factory=list)
    cost: CostBreakdown = Field(default_factory=CostBreakdown)
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
