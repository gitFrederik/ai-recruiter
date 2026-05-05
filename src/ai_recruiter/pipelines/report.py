"""Report stage: build CandidateOutcome list + Decision artifact."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

from ai_recruiter.config import get_settings
from ai_recruiter.llm import LLMClient
from ai_recruiter.models import (
    CandidateOutcome,
    CandidateRecommendation,
    CostBreakdown,
    Decision,
    EvaluationStatus,
    Recommendation,
)
from ai_recruiter.reports.interview_kit import generate_interview_questions
from ai_recruiter.storage import (
    DecisionRepository,
    EvaluationRepository,
    session_scope,
)

from .base import PipelineContext, PipelineStage


def _recommendation(score: float, rank: int) -> Recommendation:
    if rank == 0 and score >= 8.5:
        return Recommendation.strong_hire
    if score >= 7.5:
        return Recommendation.hire
    if score >= 6.0:
        return Recommendation.consider
    return Recommendation.pass_


class ReportStage(PipelineStage):
    name = "report"

    def __init__(self, *, llm: LLMClient, top_n: int = 3) -> None:
        self.llm = llm
        self.top_n = top_n

    async def run(self, ctx: PipelineContext) -> None:
        survivors = {a.applicant_id: a for a in ctx.survivors}
        rubric_by_id = {r.applicant_id: r for r in ctx.rubric_results}

        # Determine ranking: tournament if available, else rubric.overall_score.
        if ctx.tournament:
            ranking = ctx.tournament.ranking
            bt = ctx.tournament.bt_strengths
        else:
            ranking = sorted(
                rubric_by_id.keys(), key=lambda i: -rubric_by_id[i].overall_score
            )
            bt = {}

        outcomes: list[CandidateOutcome] = []
        for rank, aid in enumerate(ranking):
            applicant = survivors.get(aid)
            rubric = rubric_by_id.get(aid)
            if applicant is None or rubric is None:
                continue
            outcomes.append(
                CandidateOutcome(
                    applicant_id=aid,
                    name=applicant.name,
                    rubric=rubric,
                    rank=rank,
                    bt_strength=bt.get(aid),
                )
            )

        # Generate interview kits for finalists in parallel.
        finalists = outcomes[: self.top_n]
        if get_settings().feature_enabled("interview_kit"):
            kits = await asyncio.gather(
                *(
                    generate_interview_questions(
                        survivors[o.applicant_id], ctx.role, o.rubric, llm=self.llm
                    )
                    for o in finalists
                )
            )
            for o, qs in zip(finalists, kits, strict=True):
                o.interview_questions = qs

        ctx.finalists = outcomes

        # Persist evaluation + decision.
        cost = ctx.evaluation.cost
        cost = CostBreakdown(
            input_tokens=self.llm.cost.input_tokens,
            output_tokens=self.llm.cost.output_tokens,
            cache_read_tokens=self.llm.cost.cache_read_tokens,
            cache_creation_tokens=self.llm.cost.cache_creation_tokens,
            usd=round(self.llm.cost.usd, 4),
            by_model=self.llm.cost.by_model(),
        )
        ctx.evaluation.cost = cost
        ctx.evaluation.hard_filter = ctx.hard_filter_outcomes
        ctx.evaluation.rubric_results = ctx.rubric_results
        ctx.evaluation.tournament = ctx.tournament
        ctx.evaluation.bias_report = ctx.bias_report
        ctx.evaluation.finalists = outcomes
        ctx.evaluation.status = EvaluationStatus.completed
        ctx.evaluation.completed_at = datetime.now(UTC)

        decision = Decision(
            org_id=ctx.org_id,
            decision_id=f"dec-{uuid.uuid4().hex[:8]}",
            evaluation_id=ctx.evaluation.evaluation_id,
            role_id=ctx.role.role_id,
            recommendations=[
                CandidateRecommendation(
                    applicant_id=o.applicant_id,
                    name=o.name,
                    rank=o.rank,
                    recommendation=_recommendation(o.rubric.overall_score, o.rank),
                    rationale=o.rubric.summary,
                    risks=o.rubric.risks,
                    strengths=o.rubric.strengths,
                )
                for o in finalists
            ],
            bias_flagged=ctx.bias_report.flagged_applicants if ctx.bias_report else [],
            summary=_decision_summary(ctx.role.title, finalists),
        )

        async with session_scope() as session:
            await EvaluationRepository(session).upsert(ctx.evaluation)
            await DecisionRepository(session).upsert(decision)

        ctx.evaluation.metadata["decision_id"] = decision.decision_id


def _decision_summary(role_title: str, finalists: list[CandidateOutcome]) -> str:
    if not finalists:
        return f"No qualified candidates surfaced for {role_title}."
    top = finalists[0]
    return (
        f"Top recommendation for {role_title}: {top.name} "
        f"(rubric {top.rubric.overall_score:.1f}/10). "
        f"{len(finalists)} finalist(s) considered."
    )
