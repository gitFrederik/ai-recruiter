"""Tournament stage: runs the Swiss-style pairwise judging."""

from __future__ import annotations

from ai_recruiter.agents.ranker import run_tournament
from ai_recruiter.config import get_settings
from ai_recruiter.llm import LLMClient

from .base import PipelineContext, PipelineStage


class TournamentStage(PipelineStage):
    name = "tournament"

    def __init__(self, *, llm: LLMClient, top_k: int = 10) -> None:
        self.llm = llm
        self.top_k = top_k

    async def run(self, ctx: PipelineContext) -> None:
        if not get_settings().feature_enabled("pairwise_tournament"):
            return
        if len(ctx.rubric_results) < 2:
            return
        ctx.tournament = await run_tournament(
            ctx.survivors,
            ctx.role,
            ctx.rubric_results,
            llm=self.llm,
            top_k=self.top_k,
        )
