"""Greenhouse adapter — STUB.

To finish: read GREENHOUSE_API_KEY, hit https://harvest.greenhouse.io/v1/jobs
and /v1/applications, map fields → canonical schema. ~1 day of work.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from ai_recruiter.models import Applicant, Role

from .base import BaseATSSource


class GreenhouseSource(BaseATSSource):
    name = "greenhouse"

    async def list_open_roles(self, *, org_id: str) -> AsyncIterator[Role]:
        raise NotImplementedError("Greenhouse adapter stub")
        yield  # pragma: no cover (silences async generator type)

    async def list_applicants(
        self, *, org_id: str, role_id: str
    ) -> AsyncIterator[Applicant]:
        raise NotImplementedError("Greenhouse adapter stub")
        yield  # pragma: no cover
