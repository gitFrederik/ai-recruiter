"""Lever adapter — STUB.

To finish: read LEVER_API_KEY, hit https://api.lever.co/v1/postings and
/v1/opportunities, map fields → canonical schema.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from ai_recruiter.models import Applicant, Role

from .base import BaseATSSource


class LeverSource(BaseATSSource):
    name = "lever"

    async def list_open_roles(self, *, org_id: str) -> AsyncIterator[Role]:
        raise NotImplementedError("Lever adapter stub")
        yield  # pragma: no cover

    async def list_applicants(
        self, *, org_id: str, role_id: str
    ) -> AsyncIterator[Applicant]:
        raise NotImplementedError("Lever adapter stub")
        yield  # pragma: no cover
