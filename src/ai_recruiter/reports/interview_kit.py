"""Per-finalist interview-kit generator.

Targets the candidate's weakest rubric criteria so interviews probe what's
actually uncertain rather than re-validating obvious strengths.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ai_recruiter.llm import LLMClient
from ai_recruiter.llm.prompts import render as render_prompt
from ai_recruiter.models import Applicant, Role, RubricResult


class _Questions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[str] = Field(default_factory=list)


async def generate_interview_questions(
    applicant: Applicant, role: Role, rubric: RubricResult, *, llm: LLMClient
) -> list[str]:
    weakest = rubric.weakest_criteria(k=2)
    weakest_block = "\n".join(
        f"<weakest>{c.criterion}: {c.rationale}</weakest>" for c in weakest
    )
    user = (
        "<role_title>" + role.title + "</role_title>\n"
        "<role_description>" + role.description + "</role_description>\n"
        "<applicant_name>" + applicant.name + "</applicant_name>\n"
        "<resume>\n" + applicant.raw_text[:4000] + "\n</resume>\n"
        + weakest_block
    )
    system = render_prompt("interview_kit.v1.j2")
    out, _ = await llm.run_structured(
        response_model=_Questions,
        system=system,
        user=user,
        prompt_version="interview_kit.v1",
    )
    return out.questions
