"""Workable adapter — STUB.

To finish: hit Workable's REST API at /spi/v3/jobs and /spi/v3/candidates.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from ai_recruiter.models import Applicant, Role

from .base import BaseATSSource


class WorkableSource(BaseATSSource):
    name = "workable"

    async def list_open_roles(self, *, org_id: str) -> AsyncIterator[Role]:
        raise NotImplementedError("Workable adapter stub")
        yield  # pragma: no cover

    async def list_applicants(
        self, *, org_id: str, role_id: str
    ) -> AsyncIterator[Applicant]:
        raise NotImplementedError("Workable adapter stub")
        yield  # pragma: no cover
