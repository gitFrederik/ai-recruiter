"""LinkedIn-style JSON profile parser.

Accepts a flexible shape; missing fields fall through to defaults.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_recruiter.models import Applicant, Education, Employment

from .base import BaseResumeParser, _applicant_id


class LinkedInJsonParser(BaseResumeParser):
    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".json"

    def parse(self, path: Path, *, org_id: str) -> Applicant:
        data: dict[str, Any] = json.loads(path.read_text())
        education = [
            Education(
                institution=e.get("school", "unknown"),
                degree=e.get("degree"),
                field_of_study=e.get("field"),
                start_year=e.get("start_year"),
                end_year=e.get("end_year"),
            )
            for e in data.get("education", [])
        ]
        employment = [
            Employment(
                company=e.get("company", "unknown"),
                title=e.get("title", "unknown"),
                description=e.get("description"),
                achievements=e.get("achievements", []),
            )
            for e in data.get("employment", [])
        ]
        raw_chunks: list[str] = []
        if "name" in data:
            raw_chunks.append(str(data["name"]))
        if "headline" in data:
            raw_chunks.append(str(data["headline"]))
        for emp in data.get("employment", []):
            raw_chunks.append(f"{emp.get('title', '')} at {emp.get('company', '')}")
            raw_chunks.append(emp.get("description", "") or "")
        return Applicant(
            org_id=org_id,
            applicant_id=_applicant_id(path),
            name=data.get("name", path.stem),
            email=data.get("email"),
            phone=data.get("phone"),
            location=data.get("location"),
            visa_status=data.get("visa_status"),
            years_experience=data.get("years_experience"),
            skills=[s.lower() for s in data.get("skills", [])],
            education=education,
            employment=employment,
            raw_text="\n".join(raw_chunks),
            source="linkedin",
        )
