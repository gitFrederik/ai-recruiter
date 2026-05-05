"""DOCX resume parser via python-docx."""

from __future__ import annotations

from pathlib import Path

from docx import Document

from ai_recruiter.models import Applicant

from .base import BaseResumeParser, applicant_from_text


class DocxParser(BaseResumeParser):
    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".docx"

    def parse(self, path: Path, *, org_id: str) -> Applicant:
        doc = Document(str(path))
        raw = "\n".join(p.text for p in doc.paragraphs)
        return applicant_from_text(raw, org_id=org_id, source_path=path)
