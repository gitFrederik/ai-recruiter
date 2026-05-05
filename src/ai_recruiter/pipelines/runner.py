"""Top-level pipeline runner. Lives in its own module to avoid circular imports."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from ai_recruiter.llm import LLMClient
from ai_recruiter.models import Evaluation, EvaluationStatus, Role
from ai_recruiter.storage import EvaluationRepository, RoleRepository, session_scope
from ai_recruiter.webhooks.emitter import emit_event

from .base import PipelineContext


async def run_evaluation(
    role: Role,
    *,
    sources: Sequence[str],
    org_id: str | None = None,
    evaluation_id: str | None = None,
    enhance_parsing: bool = True,
    top_k_tournament: int = 10,
    top_n_finalists: int = 3,
) -> PipelineContext:
    """Run the full funnel for a role + sources. Returns the populated context."""
    # Lazy import to break circular dependency: planner → pipelines → planner.
    from ai_recruiter.agents.planner import plan_stages

    org_id = org_id or role.org_id
    evaluation_id = evaluation_id or f"eval-{uuid.uuid4().hex[:10]}"
    llm = LLMClient(org_id=org_id, evaluation_id=evaluation_id)

    evaluation = Evaluation(
        org_id=org_id,
        evaluation_id=evaluation_id,
        role_id=role.role_id,
        status=EvaluationStatus.running,
        created_at=datetime.now(UTC),
    )

    async with session_scope() as session:
        await RoleRepository(session).upsert(role)
        await EvaluationRepository(session).upsert(evaluation)

    await emit_event(
        org_id=org_id,
        type_="evaluation.started",
        data={"evaluation_id": evaluation_id, "role_id": role.role_id},
    )

    ctx = PipelineContext(org_id=org_id, evaluation=evaluation, role=role)
    stages = plan_stages(
        role,
        sources=sources,
        llm=llm,
        enhance_parsing=enhance_parsing,
        top_k_tournament=top_k_tournament,
        top_n_finalists=top_n_finalists,
    )

    try:
        for stage in stages:
            await stage.run(ctx)
            await emit_event(
                org_id=org_id,
                type_="stage.completed",
                data={"stage": stage.name, "evaluation_id": evaluation_id},
            )
    except Exception as e:  # pragma: no cover — surfaced to caller
        evaluation.status = EvaluationStatus.failed
        evaluation.error = repr(e)
        async with session_scope() as session:
            await EvaluationRepository(session).upsert(evaluation)
        raise

    await emit_event(
        org_id=org_id,
        type_="evaluation.completed",
        data={
            "evaluation_id": evaluation_id,
            "role_id": role.role_id,
            "finalists": [f.applicant_id for f in ctx.finalists[:3]],
            "usd": round(llm.cost.usd, 4),
        },
    )
    return ctx
