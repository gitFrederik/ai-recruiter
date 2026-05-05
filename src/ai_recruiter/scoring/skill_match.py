"""Deterministic skill-match scorer.

Computes overlap between role's must-have + nice-to-have skills and the
applicant's listed skills. Lossless, audit-friendly, free.
"""

from __future__ import annotations

from ai_recruiter.models import Applicant, CriterionScore, Role, RubricCriterion

from .base import BaseScorer, make_evidence


class SkillMatchScorer(BaseScorer):
    name = "skill_match"

    def score(
        self, applicant: Applicant, role: Role, criterion: RubricCriterion
    ) -> CriterionScore:
        applicant_skills = {s.lower().strip() for s in applicant.skills}
        must_have = {s.lower().strip() for s in role.hard_filter.must_have_skills}
        nice = {s.lower().strip() for s in role.nice_to_have_skills}

        must_hit = len(applicant_skills & must_have)
        nice_hit = len(applicant_skills & nice)

        # 7 baseline if all must-haves hit, plus +0.5 per nice-to-have, capped at 10
        if must_have and must_hit < len(must_have):
            base = 4.0 * (must_hit / max(len(must_have), 1))
        else:
            base = 7.0
        score = min(10.0, base + 0.5 * nice_hit)

        hits = sorted((applicant_skills & must_have) | (applicant_skills & nice))
        misses = sorted(must_have - applicant_skills)
        rationale_parts = []
        if hits:
            rationale_parts.append(f"matches {len(hits)} skills: {', '.join(hits)}")
        if misses:
            rationale_parts.append(f"missing must-haves: {', '.join(misses)}")
        if not rationale_parts:
            rationale_parts.append("no listed skills overlap with role requirements")
        rationale = "; ".join(rationale_parts).capitalize() + "."

        evidence_quote = (
            f"Skills: {', '.join(sorted(applicant_skills)[:8])}"
            if applicant_skills
            else "No skills section parsed."
        )
        return CriterionScore(
            criterion=criterion.name,
            score=round(score, 2),
            rationale=rationale,
            evidence=[make_evidence(evidence_quote, "Listed in resume skills section.")],
            weight=criterion.weight,
        )
