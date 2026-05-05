"""Pipeline stage abstraction. Each stage mutates the shared context."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from ai_recruiter.models import (
    Applicant,
    BiasReport,
    CandidateOutcome,
    Evaluation,
    HardFilterOutcome,
    Role,
    RubricResult,
    TournamentResult,
)


@dataclass
class PipelineContext:
    """Shared mutable state across the funnel. Stages read + write here."""

    org_id: str
    evaluation: Evaluation
    role: Role
    applicants: list[Applicant] = field(default_factory=list)
    survivors: list[Applicant] = field(default_factory=list)
    hard_filter_outcomes: list[HardFilterOutcome] = field(default_factory=list)
    rubric_results: list[RubricResult] = field(default_factory=list)
    redacted_rubric_results: list[RubricResult] | None = None
    tournament: TournamentResult | None = None
    bias_report: BiasReport | None = None
    finalists: list[CandidateOutcome] = field(default_factory=list)


class PipelineStage(ABC):
    """One funnel stage. Async so LLM calls can fan out cleanly."""

    name: str

    @abstractmethod
    async def run(self, ctx: PipelineContext) -> None: ...
