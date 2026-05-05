"""Candidate routes: per-candidate report + recruiter feedback."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ai_recruiter.feedback.reranker import record_label
from ai_recruiter.reports import render_html, render_markdown
from ai_recruiter.storage import (
    ApplicantRepository,
    EvaluationRepository,
    FeedbackRepository,
    RoleRepository,
)

from .deps import get_org_id, get_session

router = APIRouter(prefix="/candidates", tags=["candidates"])


class FeedbackPayload(BaseModel):
    evaluation_id: str
    role_id: str
    label: str  # good_fit | bad_fit


@router.get("/{applicant_id}")
async def get_candidate(
    applicant_id: str,
    org_id: str = Depends(get_org_id),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    applicant = await ApplicantRepository(session).get(org_id, applicant_id)
    if applicant is None:
        raise HTTPException(404, "applicant not found")
    return applicant.model_dump(mode="json")


@router.get("/{applicant_id}/report")
async def candidate_report(
    applicant_id: str,
    evaluation_id: str,
    fmt: str = "markdown",
    org_id: str = Depends(get_org_id),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Per-candidate slice of the evaluation report."""
    evaluation = await EvaluationRepository(session).get(org_id, evaluation_id)
    if evaluation is None:
        raise HTTPException(404, "evaluation not found")
    finalists = [f for f in evaluation.finalists if f.applicant_id == applicant_id]
    if not finalists:
        raise HTTPException(404, "candidate not in evaluation finalists")

    role = await RoleRepository(session).get(org_id, evaluation.role_id)
    if role is None:
        raise HTTPException(404, "role not found")

    if fmt == "html":
        body = render_html(
            role=role,
            evaluation=evaluation,
            finalists=finalists,
            bias_report=evaluation.bias_report,
            cost=evaluation.cost,
        )
        return Response(content=body, media_type="text/html")
    body = render_markdown(
        role=role,
        evaluation=evaluation,
        finalists=finalists,
        bias_report=evaluation.bias_report,
        cost=evaluation.cost,
    )
    return Response(content=body, media_type="text/markdown")


@router.post("/{applicant_id}/feedback", status_code=204)
async def submit_feedback(
    applicant_id: str,
    payload: FeedbackPayload,
    org_id: str = Depends(get_org_id),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Record a recruiter's good_fit / bad_fit label. Feeds the re-ranker."""
    if payload.label not in {"good_fit", "bad_fit"}:
        raise HTTPException(400, "label must be good_fit or bad_fit")
    evaluation = await EvaluationRepository(session).get(org_id, payload.evaluation_id)
    if evaluation is None:
        raise HTTPException(404, "evaluation not found")
    rubric = next(
        (r for r in evaluation.rubric_results if r.applicant_id == applicant_id), None
    )
    if rubric is None:
        raise HTTPException(404, "candidate not scored in this evaluation")
    features = {c.criterion: c.score for c in rubric.criterion_scores}
    await FeedbackRepository(session).record(
        org_id=org_id,
        role_id=payload.role_id,
        applicant_id=applicant_id,
        label=payload.label,
        rubric_features=features,
    )
    await session.commit()
    record_label(org_id, payload.role_id, applicant_id, payload.label)
    return Response(status_code=204)
