"""ATS adapter interface.

INTENTIONAL STUB. Each vendor (Greenhouse, Lever, Workable) implements this
to pull job postings + applicants into our canonical schema. No real auth
or HTTP client is wired up — concrete classes raise `NotImplementedError`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from ai_recruiter.models import Applicant, Role


class BaseATSSource(ABC):
    """Vendor-agnostic ATS pull adapter."""

    name: str

    @abstractmethod
    def list_open_roles(self, *, org_id: str) -> AsyncIterator[Role]: ...

    @abstractmethod
    def list_applicants(
        self, *, org_id: str, role_id: str
    ) -> AsyncIterator[Applicant]: ...
