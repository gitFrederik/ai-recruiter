"""Ingest stage: load applicants from disk + LLM-fallback enrichment."""

from __future__ import annotations

import asyncio
from pathlib import Path

from ai_recruiter.llm import LLMClient
from ai_recruiter.parsers import llm_enhance, parse_directory, parse_resume
from ai_recruiter.storage import ApplicantRepository, session_scope

from .base import PipelineContext, PipelineStage


class IngestStage(PipelineStage):
    name = "ingest"

    def __init__(
        self, *, sources: list[Path | str], llm: LLMClient, enhance: bool = True
    ) -> None:
        self.sources = sources
        self.llm = llm
        self.enhance = enhance

    async def run(self, ctx: PipelineContext) -> None:
        applicants = []
        for src in self.sources:
            p = Path(src)
            if p.is_dir():
                applicants.extend(parse_directory(p, org_id=ctx.org_id))
            else:
                applicants.append(parse_resume(p, org_id=ctx.org_id))

        if self.enhance:
            applicants = await asyncio.gather(
                *(llm_enhance(a, llm=self.llm) for a in applicants)
            )

        async with session_scope() as session:
            repo = ApplicantRepository(session)
            for a in applicants:
                await repo.upsert(a)

        ctx.applicants = list(applicants)
