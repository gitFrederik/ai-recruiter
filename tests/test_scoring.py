"""Scoring registry + deterministic skill_match tests."""

from __future__ import annotations

from ai_recruiter.models import Applicant, HardFilter, Role, RubricCriterion
from ai_recruiter.scoring import SCORER_REGISTRY, SkillMatchScorer, get_scorer


def _role(must_have, nice):
    return Role(
        org_id="o",
        role_id="r",
        title="t",
        description="d",
        nice_to_have_skills=nice,
        hard_filter=HardFilter(must_have_skills=must_have),
        rubric=[
            RubricCriterion(
                name="skill_match", description="skills", scorer="skill_match"
            )
        ],
    )


def test_registry_contains_skill_match():
    assert "skill_match" in SCORER_REGISTRY
    assert isinstance(get_scorer("skill_match"), SkillMatchScorer)


def test_skill_match_perfect_overlap():
    role = _role(must_have=["python"], nice=["kafka", "postgres"])
    a = Applicant(
        org_id="o",
        applicant_id="x",
        name="x",
        skills=["python", "kafka", "postgres"],
        raw_text="r",
    )
    score = SkillMatchScorer().score(a, role, role.rubric[0])
    assert score.score == 8.0  # 7 base (all must-haves) + 0.5*2 nice = 8.0
    assert "python" in score.evidence[0].quote.lower()


def test_skill_match_missing_must_have():
    role = _role(must_have=["python", "go"], nice=[])
    a = Applicant(
        org_id="o",
        applicant_id="x",
        name="x",
        skills=["python"],
        raw_text="r",
    )
    score = SkillMatchScorer().score(a, role, role.rubric[0])
    assert score.score < 4.5  # half of must-haves missing
    assert "missing" in score.rationale.lower()


def test_skill_match_no_skills():
    role = _role(must_have=["python"], nice=["kafka"])
    a = Applicant(org_id="o", applicant_id="x", name="x", skills=[], raw_text="r")
    score = SkillMatchScorer().score(a, role, role.rubric[0])
    assert score.score == 0.0
    assert "missing" in score.rationale.lower()
