"""Per-applicant rubric scoring orchestrator.

Runs one structured LLM call per applicant covering the full rubric, then
overrides any criterion that has a registered deterministic scorer.
"""

from __future__ import annotations

from ai_recruiter.llm import LLMClient
from ai_recruiter.llm.prompts import render as render_prompt
from ai_recruiter.models import Applicant, CriterionScore, Role, RubricResult
from ai_recruiter.scoring import get_scorer


def _system_prompt(prompt_version: str) -> str:
    return render_prompt(f"{prompt_version}.j2")


def _user_prompt(applicant: Applicant, role: Role) -> str:
    # Put each criterion name on its own line, with description below — easier
    # for the model (and the stub regex) to extract just the name.
    criteria_block = "\n".join(
        f"- name: {c.name}\n  weight: {c.weight}\n  description: {c.description}"
        for c in role.rubric
    )
    return (
        "<applicant_id>" + applicant.applicant_id + "</applicant_id>\n"
        "<role_id>" + role.role_id + "</role_id>\n"
        "<applicant_name>" + applicant.name + "</applicant_name>\n"
        "<role_title>" + role.title + "</role_title>\n"
        "<role_description>" + role.description + "</role_description>\n"
        "<must_have_skills>" + ", ".join(role.hard_filter.must_have_skills) + "</must_have_skills>\n"
        "<nice_to_have_skills>" + ", ".join(role.nice_to_have_skills) + "</nice_to_have_skills>\n"
        "<criteria>\n" + criteria_block + "\n</criteria>\n"
        "<resume>\n" + applicant.raw_text[:8000] + "\n</resume>\n"
    )


def _apply_deterministic_overrides(
    rubric: RubricResult, applicant: Applicant, role: Role
) -> RubricResult:
    """Replace LLM-scored criterion with a deterministic score where one is registered."""
    overrides: dict[str, CriterionScore] = {}
    for crit in role.rubric:
        scorer = get_scorer(crit.scorer)
        if scorer is None:
            continue
        overrides[crit.name] = scorer.score(applicant, role, crit)

    if not overrides:
        return rubric

    new_scores = [overrides.get(c.criterion, c) for c in rubric.criterion_scores]
    new_overall = (
        sum(c.score * c.weight for c in new_scores) / max(sum(c.weight for c in new_scores), 1.0)
    )
    return rubric.model_copy(
        update={
            "criterion_scores": new_scores,
            "overall_score": round(new_overall, 2),
        }
    )


async def score_applicant(
    applicant: Applicant,
    role: Role,
    *,
    llm: LLMClient,
    prompt_version: str = "rubric_score.v1",
) -> RubricResult:
    system = _system_prompt(prompt_version)
    user = _user_prompt(applicant, role)
    rubric, _ = await llm.run_structured(
        response_model=RubricResult,
        system=system,
        user=user,
        prompt_version=prompt_version,
        evidence_source=applicant.raw_text,
    )
    return _apply_deterministic_overrides(rubric, applicant, role)
