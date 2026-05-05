"""Evaluation routes: kick off + check status + retrieve results."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ai_recruiter.config import get_settings
from ai_recruiter.models import EvaluationStatus, Role
from ai_recruiter.pipelines import run_evaluation
from ai_recruiter.storage import EvaluationRepository

from .deps import get_org_id, get_session

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


class EvaluationCreate(BaseModel):
    role_yaml_path: str
    applicants_path: str
    top_n: int = 3
    enhance_parsing: bool = False


class EvaluationCreated(BaseModel):
    evaluation_id: str
    status: str


@router.post("", response_model=EvaluationCreated, status_code=202)
async def create_evaluation(
    body: EvaluationCreate,
    background: BackgroundTasks,
    org_id: str = Depends(get_org_id),
) -> EvaluationCreated:
    role_path = Path(body.role_yaml_path)
    applicants_path = Path(body.applicants_path)
    if not role_path.exists():
        raise HTTPException(404, f"role yaml not found: {role_path}")
    if not applicants_path.exists():
        raise HTTPException(404, f"applicants path not found: {applicants_path}")

    role = Role.from_yaml(role_path, org_id=org_id)
    evaluation_id = f"eval-{uuid.uuid4().hex[:10]}"

    async def _runner() -> None:
        await run_evaluation(
            role,
            sources=[str(applicants_path)],
            org_id=org_id,
            evaluation_id=evaluation_id,
            top_n_finalists=body.top_n,
            enhance_parsing=body.enhance_parsing,
        )

    background.add_task(_runner)
    return EvaluationCreated(evaluation_id=evaluation_id, status=EvaluationStatus.pending.value)


@router.get("/{evaluation_id}")
async def get_evaluation(
    evaluation_id: str,
    org_id: str = Depends(get_org_id),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    repo = EvaluationRepository(session)
    evaluation = await repo.get(org_id, evaluation_id)
    if evaluation is None:
        raise HTTPException(404, "evaluation not found")
    settings = get_settings()
    return {
        "evaluation": evaluation.model_dump(mode="json"),
        "llm_mode": settings.llm_mode,
    }
