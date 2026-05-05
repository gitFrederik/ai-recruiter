"""Repository pattern. Every method takes an explicit `org_id` for tenant safety."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_recruiter.models import Applicant, Decision, Evaluation, Role

from .orm import (
    ApplicantRow,
    DecisionRow,
    EvaluationRow,
    EventRow,
    FeedbackRow,
    LLMCacheRow,
    LLMCallLogRow,
    RoleRow,
)


class ApplicantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert(self, applicant: Applicant) -> None:
        stmt = sqlite_insert(ApplicantRow).values(
            org_id=applicant.org_id,
            applicant_id=applicant.applicant_id,
            name=applicant.name,
            email=applicant.email,
            source=applicant.source,
            payload=applicant.model_dump(mode="json"),
            raw_text=applicant.raw_text,
            content_hash=applicant.content_hash(),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["org_id", "applicant_id"],
            set_={
                "name": stmt.excluded.name,
                "email": stmt.excluded.email,
                "source": stmt.excluded.source,
                "payload": stmt.excluded.payload,
                "raw_text": stmt.excluded.raw_text,
                "content_hash": stmt.excluded.content_hash,
            },
        )
        await self.session.execute(stmt)

    async def get(self, org_id: str, applicant_id: str) -> Applicant | None:
        stmt = select(ApplicantRow).where(
            ApplicantRow.org_id == org_id,
            ApplicantRow.applicant_id == applicant_id,
        )
        row = (await self.session.execute(stmt)).scalar_one_or_none()
        if row is None:
            return None
        return Applicant.model_validate(row.payload)

    async def list_for_org(self, org_id: str) -> list[Applicant]:
        stmt = select(ApplicantRow).where(ApplicantRow.org_id == org_id)
        rows = (await self.session.execute(stmt)).scalars().all()
        return [Applicant.model_validate(r.payload) for r in rows]


class RoleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert(self, role: Role) -> None:
        stmt = sqlite_insert(RoleRow).values(
            org_id=role.org_id,
            role_id=role.role_id,
            title=role.title,
            payload=role.model_dump(mode="json"),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["org_id", "role_id"],
            set_={"title": stmt.excluded.title, "payload": stmt.excluded.payload},
        )
        await self.session.execute(stmt)

    async def get(self, org_id: str, role_id: str) -> Role | None:
        stmt = select(RoleRow).where(RoleRow.org_id == org_id, RoleRow.role_id == role_id)
        row = (await self.session.execute(stmt)).scalar_one_or_none()
        return Role.model_validate(row.payload) if row else None


class EvaluationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert(self, evaluation: Evaluation) -> None:
        stmt = sqlite_insert(EvaluationRow).values(
            org_id=evaluation.org_id,
            evaluation_id=evaluation.evaluation_id,
            role_id=evaluation.role_id,
            status=evaluation.status.value,
            payload=evaluation.model_dump(mode="json"),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["org_id", "evaluation_id"],
            set_={
                "status": stmt.excluded.status,
                "role_id": stmt.excluded.role_id,
                "payload": stmt.excluded.payload,
            },
        )
        await self.session.execute(stmt)

    async def get(self, org_id: str, evaluation_id: str) -> Evaluation | None:
        stmt = select(EvaluationRow).where(
            EvaluationRow.org_id == org_id, EvaluationRow.evaluation_id == evaluation_id
        )
        row = (await self.session.execute(stmt)).scalar_one_or_none()
        return Evaluation.model_validate(row.payload) if row else None


class DecisionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert(self, decision: Decision) -> None:
        stmt = sqlite_insert(DecisionRow).values(
            org_id=decision.org_id,
            decision_id=decision.decision_id,
            evaluation_id=decision.evaluation_id,
            payload=decision.model_dump(mode="json"),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["org_id", "decision_id"],
            set_={
                "evaluation_id": stmt.excluded.evaluation_id,
                "payload": stmt.excluded.payload,
            },
        )
        await self.session.execute(stmt)


class CacheRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, org_id: str, cache_key: str) -> dict[str, Any] | None:
        stmt = select(LLMCacheRow).where(
            LLMCacheRow.org_id == org_id, LLMCacheRow.cache_key == cache_key
        )
        row = (await self.session.execute(stmt)).scalar_one_or_none()
        return row.response if row else None

    async def put(
        self,
        org_id: str,
        cache_key: str,
        response: dict[str, Any],
        *,
        model: str,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        stmt = sqlite_insert(LLMCacheRow).values(
            org_id=org_id,
            cache_key=cache_key,
            response=response,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["org_id", "cache_key"],
            set_={"response": stmt.excluded.response},
        )
        await self.session.execute(stmt)


class CallLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        *,
        org_id: str,
        evaluation_id: str | None,
        model: str,
        prompt_version: str,
        cache_hit: bool,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
        usd: float,
    ) -> None:
        self.session.add(
            LLMCallLogRow(
                org_id=org_id,
                evaluation_id=evaluation_id,
                model=model,
                prompt_version=prompt_version,
                cache_hit=cache_hit,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                usd=usd,
            )
        )


class FeedbackRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        *,
        org_id: str,
        role_id: str,
        applicant_id: str,
        label: str,
        rubric_features: dict[str, float],
    ) -> None:
        self.session.add(
            FeedbackRow(
                org_id=org_id,
                role_id=role_id,
                applicant_id=applicant_id,
                label=label,
                rubric_features=rubric_features,
            )
        )

    async def list_for_role(self, org_id: str, role_id: str) -> list[FeedbackRow]:
        stmt = select(FeedbackRow).where(
            FeedbackRow.org_id == org_id, FeedbackRow.role_id == role_id
        )
        return list((await self.session.execute(stmt)).scalars().all())


class EventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self, *, org_id: str, event_id: str, type_: str, data: dict[str, Any]
    ) -> None:
        self.session.add(
            EventRow(org_id=org_id, event_id=event_id, type=type_, data=data)
        )
