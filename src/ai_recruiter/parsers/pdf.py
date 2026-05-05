"""PDF resume parser via pypdf."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from ai_recruiter.models import Applicant

from .base import BaseResumeParser, applicant_from_text


class PdfParser(BaseResumeParser):
    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".pdf"

    def parse(self, path: Path, *, org_id: str) -> Applicant:
        reader = PdfReader(str(path))
        pages = [p.extract_text() or "" for p in reader.pages]
        raw = "\n".join(pages)
        return applicant_from_text(raw, org_id=org_id, source_path=path)
