"""LLM-driven structured extraction for messy or low-yield text resumes.

Use only when the heuristic parser yields too little signal. Cheap model.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ai_recruiter.config import get_settings
from ai_recruiter.llm import LLMClient
from ai_recruiter.models import Applicant


class ParsedResume(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    email: str | None = None
    skills: list[str] = Field(default_factory=list)
    years_experience: float | None = None
    summary: str = ""


PARSE_PROMPT = (
    "You are extracting structured fields from a resume. Return only the requested "
    "JSON. Use null for unknown fields."
)


async def llm_enhance(applicant: Applicant, *, llm: LLMClient) -> Applicant:
    """Fill in name/email/skills/years_experience using the LLM if heuristics missed."""
    needs_help = (
        not applicant.skills
        or applicant.years_experience is None
        or applicant.email is None
    )
    if not needs_help:
        return applicant
    settings = get_settings()
    user = f"<resume>{applicant.raw_text[:6000]}</resume>"
    parsed, _ = await llm.run_structured(
        response_model=ParsedResume,
        system=PARSE_PROMPT,
        user=user,
        prompt_version="parse_fallback.v1",
        model=settings.llm_model_cheap,
    )
    merged = applicant.model_copy(
        update={
            "name": applicant.name or parsed.name,
            "email": applicant.email or parsed.email,
            "skills": applicant.skills or [s.lower() for s in parsed.skills],
            "years_experience": (
                applicant.years_experience
                if applicant.years_experience is not None
                else parsed.years_experience
            ),
        }
    )
    return merged
