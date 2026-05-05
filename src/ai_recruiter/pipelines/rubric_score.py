"""Rubric scoring stage. Fans out one LLM call per surviving applicant."""

from __future__ import annotations

import asyncio

from ai_recruiter.agents.evaluator import score_applicant
from ai_recruiter.llm import LLMClient
from ai_recruiter.models import Applicant, RubricResult

from .base import PipelineContext, PipelineStage


class RubricScoreStage(PipelineStage):
    name = "rubric_score"

    def __init__(self, *, llm: LLMClient, concurrency: int = 5) -> None:
        self.llm = llm
        self.semaphore = asyncio.Semaphore(concurrency)

    async def run(self, ctx: PipelineContext) -> None:
        async def score_one(a: Applicant) -> RubricResult:
            async with self.semaphore:
                return await score_applicant(a, ctx.role, llm=self.llm)

        results = await asyncio.gather(*(score_one(a) for a in ctx.survivors))
        ctx.rubric_results = list(results)
