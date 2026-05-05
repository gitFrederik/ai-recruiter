"""Planner: decides which pipeline stages to run for a given role + tenant.

This is intentionally simple — feature flags + cardinality drive stage
inclusion. The "agent" framing is here so future versions can use an LLM
(e.g. a strategy planner) to choose stages dynamically.
"""

from __future__ import annotations

from collections.abc import Sequence

from ai_recruiter.config import get_settings
from ai_recruiter.llm import LLMClient
from ai_recruiter.models import Role
from ai_recruiter.pipelines.base import PipelineStage
from ai_recruiter.pipelines.bias_check import BiasCheckStage
from ai_recruiter.pipelines.hard_filter import HardFilterStage
from ai_recruiter.pipelines.ingest import IngestStage
from ai_recruiter.pipelines.report import ReportStage
from ai_recruiter.pipelines.rubric_score import RubricScoreStage
from ai_recruiter.pipelines.tournament import TournamentStage


def plan_stages(
    role: Role,
    *,
    sources: Sequence[str],
    llm: LLMClient,
    enhance_parsing: bool = True,
    top_k_tournament: int = 10,
    top_n_finalists: int = 3,
) -> list[PipelineStage]:
    settings = get_settings()
    stages: list[PipelineStage] = [
        IngestStage(sources=list(sources), llm=llm, enhance=enhance_parsing),
        HardFilterStage(),
        RubricScoreStage(llm=llm),
    ]
    if settings.feature_enabled("pairwise_tournament"):
        stages.append(TournamentStage(llm=llm, top_k=top_k_tournament))
    if settings.feature_enabled("bias_audit"):
        stages.append(BiasCheckStage(llm=llm))
    stages.append(ReportStage(llm=llm, top_n=top_n_finalists))
    return stages
