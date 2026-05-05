"""Base parser interface. Concrete parsers normalize input → Applicant."""

from __future__ import annotations

import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from ai_recruiter.models import Applicant


class BaseResumeParser(ABC):
    """Base for resume parsers. Implementations dispatch on file extension."""

    @abstractmethod
    def supports(self, path: Path) -> bool: ...

    @abstractmethod
    def parse(self, path: Path, *, org_id: str) -> Applicant: ...


_EMAIL_RE = re.compile(r"[\w._%+-]+@[\w.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
_SKILL_HINT_RE = re.compile(
    r"(?im)^(?:skills?|technical skills?|tech stack)\s*[:\-—]\s*(.+)$"
)


def applicant_from_text(
    raw_text: str, *, org_id: str, source_path: Path, source: str = "upload"
) -> Applicant:
    """Cheap heuristics that work on most resumes. LLM fallback handles the rest."""
    name = _guess_name(raw_text, source_path)
    email_match = _EMAIL_RE.search(raw_text)
    phone_match = _PHONE_RE.search(raw_text)
    skills = _extract_skills(raw_text)
    years = _guess_years_experience(raw_text)
    return Applicant(
        org_id=org_id,
        applicant_id=_applicant_id(source_path),
        name=name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0).strip() if phone_match else None,
        skills=skills,
        years_experience=years,
        raw_text=raw_text,
        source=source,
    )


def _applicant_id(path: Path) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", path.stem.lower()).strip("-")
    return base or f"applicant-{uuid.uuid4().hex[:8]}"


def _guess_name(text: str, path: Path) -> str:
    """First plausible name line, else filename."""
    for line in text.splitlines()[:6]:
        s = line.strip()
        if not s:
            continue
        # Skip lines that look like emails, phones, headings
        if "@" in s or _PHONE_RE.search(s):
            continue
        if s.isupper():
            return s.title()
        if 2 <= len(s.split()) <= 5 and s[0].isupper():
            return s
    return path.stem.replace("_", " ").replace("-", " ").title()


def _extract_skills(text: str) -> list[str]:
    skills: list[str] = []
    for m in _SKILL_HINT_RE.finditer(text):
        chunk = m.group(1)
        for raw in re.split(r"[,;|/•·]| and ", chunk):
            s = raw.strip().lower()
            if s and len(s) <= 40:
                skills.append(s)
    # Deduplicate preserving order
    seen: set[str] = set()
    out: list[str] = []
    for s in skills:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _guess_years_experience(text: str) -> float | None:
    m = re.search(r"(\d{1,2})\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp)", text, re.I)
    return float(m.group(1)) if m else None
