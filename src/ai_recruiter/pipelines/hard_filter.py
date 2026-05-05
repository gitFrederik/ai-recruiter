"""Hard filter: cheap deterministic checks. No LLM tokens spent on disqualified."""

from __future__ import annotations

from ai_recruiter.models import Applicant, HardFilterOutcome, Role

from .base import PipelineContext, PipelineStage


def evaluate_applicant(applicant: Applicant, role: Role) -> HardFilterOutcome:
    reasons: list[str] = []
    f = role.hard_filter

    if f.must_have_skills:
        applicant_skills = {s.lower().strip() for s in applicant.skills}
        missing = [s for s in f.must_have_skills if s.lower().strip() not in applicant_skills]
        if missing:
            reasons.append("missing must-have skills: " + ", ".join(missing))

    if f.min_years_experience is not None:
        years = applicant.years_experience or 0.0
        if years < f.min_years_experience:
            reasons.append(
                f"only {years:.1f} years experience (need ≥ {f.min_years_experience})"
            )

    if f.allowed_locations:
        loc = (applicant.location or "").lower()
        if not any(allowed.lower() in loc for allowed in f.allowed_locations):
            reasons.append("location not allow-listed")

    if f.allowed_visa_status:
        visa = (applicant.visa_status or "").lower()
        if not any(allowed.lower() in visa for allowed in f.allowed_visa_status):
            reasons.append("visa status not allow-listed")

    return HardFilterOutcome(
        applicant_id=applicant.applicant_id,
        passed=not reasons,
        reasons=reasons,
    )


class HardFilterStage(PipelineStage):
    name = "hard_filter"

    async def run(self, ctx: PipelineContext) -> None:
        outcomes = [evaluate_applicant(a, ctx.role) for a in ctx.applicants]
        ctx.hard_filter_outcomes = outcomes
        passing_ids = {o.applicant_id for o in outcomes if o.passed}
        ctx.survivors = [a for a in ctx.applicants if a.applicant_id in passing_ids]
