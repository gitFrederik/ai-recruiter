"""Schema round-trip tests + validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ai_recruiter.models import (
    Applicant,
    CriterionScore,
    Evidence,
    Role,
    RubricCriterion,
    RubricResult,
)


def test_applicant_round_trip():
    a = Applicant(
        org_id="o1",
        applicant_id="alice",
        name="Alice",
        skills=["python", "go"],
        raw_text="hello world",
    )
    js = a.model_dump_json()
    b = Applicant.model_validate_json(js)
    assert b == a
    # content_hash is stable for the same identifying content
    assert a.content_hash() == b.content_hash()


def test_role_requires_rubric(tmp_path):
    yaml_content = """
org_id: o1
role_id: r1
title: Engineer
description: A role
rubric: []
"""
    p = tmp_path / "role.yaml"
    p.write_text(yaml_content)
    with pytest.raises(ValidationError):
        Role.from_yaml(p)


def test_role_unique_criteria(tmp_path):
    yaml_content = """
org_id: o1
role_id: r1
title: Engineer
description: A role
rubric:
  - {name: x, description: a, weight: 1, scorer: skill_match}
  - {name: x, description: b, weight: 1, scorer: skill_match}
"""
    p = tmp_path / "role.yaml"
    p.write_text(yaml_content)
    with pytest.raises(ValidationError):
        Role.from_yaml(p)


def test_rubric_result_weighted_total():
    cs = [
        CriterionScore(criterion="a", score=8, rationale="r", evidence=[], weight=2),
        CriterionScore(criterion="b", score=4, rationale="r", evidence=[], weight=1),
    ]
    r = RubricResult(
        applicant_id="x",
        role_id="y",
        criterion_scores=cs,
        overall_score=6.7,
        summary="s",
    )
    # weighted = (8*2 + 4*1) / (2+1) = 20/3 ≈ 6.667
    assert abs(r.weighted_total() - 20 / 3) < 1e-6


def test_evidence_quote_required():
    with pytest.raises(ValidationError):
        Evidence(quote="", relevance="r")


def test_rubric_criterion_defaults():
    c = RubricCriterion(name="x", description="d", scorer="skill_match")
    assert c.weight == 1.0
