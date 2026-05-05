"""Resume parsers. Dispatch on extension; LLM fallback fills gaps."""

from __future__ import annotations

from pathlib import Path

from ai_recruiter.models import Applicant

from .base import BaseResumeParser
from .docx import DocxParser
from .linkedin_json import LinkedInJsonParser
from .llm_fallback import llm_enhance
from .pdf import PdfParser
from .text import TextParser

_PARSERS: list[BaseResumeParser] = [
    PdfParser(),
    DocxParser(),
    LinkedInJsonParser(),
    TextParser(),
]


def parse_resume(path: Path | str, *, org_id: str) -> Applicant:
    """Dispatch on file extension. Raises if no parser supports the format."""
    p = Path(path)
    for parser in _PARSERS:
        if parser.supports(p):
            return parser.parse(p, org_id=org_id)
    raise ValueError(f"no parser supports {p.suffix} for {p}")


def parse_directory(directory: Path | str, *, org_id: str) -> list[Applicant]:
    """Parse every supported resume in a directory (non-recursive)."""
    d = Path(directory)
    out: list[Applicant] = []
    for path in sorted(d.iterdir()):
        if path.is_file() and any(parser.supports(path) for parser in _PARSERS):
            out.append(parse_resume(path, org_id=org_id))
    return out


__all__ = [
    "BaseResumeParser",
    "DocxParser",
    "LinkedInJsonParser",
    "PdfParser",
    "TextParser",
    "llm_enhance",
    "parse_directory",
    "parse_resume",
]
