"""Deterministic experience-depth scorer (optional override).

Not registered by default — `BaseScorer` subclasses are opt-in. Customers
who want a hard, audit-friendly experience-years rule can register this
scorer in their tenant config; otherwise the LLM rubric pass handles it.
"""

from __future__ import annotations

from ai_recruiter.models import Applicant, CriterionScore, Role, RubricCriterion

from .base import BaseScorer, make_evidence


class ExperienceDepthScorer(BaseScorer):
    name = "experience_depth"

    def score(
        self, applicant: Applicant, role: Role, criterion: RubricCriterion
    ) -> CriterionScore:
        years = applicant.years_experience or 0.0
        target = (role.hard_filter.min_years_experience or 0) + 3  # "senior+" cushion
        ratio = min(years / max(target, 1), 1.5)
        score = round(min(10.0, 5.0 + 3.0 * ratio), 2)
        return CriterionScore(
            criterion=criterion.name,
            score=score,
            rationale=f"{years:.1f} years vs. target {target:.1f}.",
            evidence=[make_evidence(applicant.raw_text[:300], "Career timeline length.")],
            weight=criterion.weight,
        )
