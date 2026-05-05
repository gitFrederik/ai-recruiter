"""Plain-text resume parser."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from ai_recruiter.models import Applicant

from .base import BaseResumeParser, applicant_from_text


class TextParser(BaseResumeParser):
    EXTS: ClassVar[frozenset[str]] = frozenset({".txt", ".md"})

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() in self.EXTS

    def parse(self, path: Path, *, org_id: str) -> Applicant:
        raw = path.read_text(encoding="utf-8", errors="replace")
        return applicant_from_text(raw, org_id=org_id, source_path=path)
