"""Golden end-to-end test: stub-mode demo run produces stable output shape."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_recruiter.agents.ranker import bradley_terry
from ai_recruiter.models import EvaluationStatus, PairwiseMatch, Role
from ai_recruiter.pipelines import run_evaluation


@pytest.mark.asyncio
async def test_demo_e2e(db, sample_role_path: Path, sample_resumes_dir: Path):
    role = Role.from_yaml(sample_role_path, org_id="test-org")
    ctx = await run_evaluation(
        role,
        sources=[str(sample_resumes_dir)],
        org_id="test-org",
        enhance_parsing=False,
    )
    assert ctx.evaluation.status == EvaluationStatus.completed
    assert len(ctx.applicants) >= 8
    assert len(ctx.survivors) >= 1
    assert len(ctx.rubric_results) == len(ctx.survivors)
    assert ctx.tournament is not None
    assert len(ctx.tournament.matches) > 0
    assert ctx.tournament.ranking
    assert ctx.bias_report is not None
    assert -1.0 <= ctx.bias_report.kendall_tau <= 1.0
    # finalists are populated and have interview questions
    assert ctx.finalists
    top = ctx.finalists[0]
    assert top.rank == 0
    assert top.interview_questions
    # cost is a positive number in stub mode (rough estimate from chars)
    assert ctx.evaluation.cost.usd >= 0.0


@pytest.mark.asyncio
async def test_hard_filter_disqualifies(db, sample_role_path: Path, tmp_path: Path):
    role = Role.from_yaml(sample_role_path, org_id="test-org")
    # A deliberately under-qualified candidate (years missing the cutoff)
    junior = tmp_path / "junior.txt"
    junior.write_text(
        "Pat Junior\npat@example.com\n\n2 years of experience as a Python developer.\n"
        "SKILLS: python, postgres\n"
    )
    ctx = await run_evaluation(
        role,
        sources=[str(junior)],
        org_id="test-org",
        enhance_parsing=False,
    )
    outcomes = ctx.hard_filter_outcomes
    assert outcomes
    assert not outcomes[0].passed
    assert any("years" in r for r in outcomes[0].reasons)


def test_bradley_terry_handles_clear_winner():
    matches = [
        PairwiseMatch(a_id="a", b_id="b", winner_id="a", rationale="x"),
        PairwiseMatch(a_id="a", b_id="c", winner_id="a", rationale="x"),
        PairwiseMatch(a_id="b", b_id="c", winner_id="b", rationale="x"),
    ]
    strengths = bradley_terry(matches, ["a", "b", "c"])
    assert strengths["a"] > strengths["b"] > strengths["c"]


def test_bradley_terry_single_candidate():
    assert bradley_terry([], ["only"]) == {"only": 1.0}
