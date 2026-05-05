"""Smoke tests for markdown/HTML rendering."""

from __future__ import annotations

import pytest

from ai_recruiter.models import Role
from ai_recruiter.pipelines import run_evaluation
from ai_recruiter.reports import render_html, render_markdown


@pytest.mark.asyncio
async def test_render_markdown_and_html_from_real_run(
    db, sample_role_path, sample_resumes_dir
):
    role = Role.from_yaml(sample_role_path, org_id="test-org")
    ctx = await run_evaluation(
        role,
        sources=[str(sample_resumes_dir)],
        org_id="test-org",
        enhance_parsing=False,
        top_n_finalists=2,
    )
    md = render_markdown(
        role=role,
        evaluation=ctx.evaluation,
        finalists=ctx.finalists,
        bias_report=ctx.bias_report,
        cost=ctx.evaluation.cost,
    )
    assert "Hiring brief" in md
    assert "Recommendation" in md
    assert "Top " in md and "Candidates" in md
    assert "Bias audit" in md
    assert "Cost breakdown" in md

    html = render_html(
        role=role,
        evaluation=ctx.evaluation,
        finalists=ctx.finalists,
        bias_report=ctx.bias_report,
        cost=ctx.evaluation.cost,
    )
    assert "<html>" in html
    assert "Senior Backend" in html
    assert "<table>" in html  # bias / cost section


def test_render_markdown_no_finalists(db, sample_role_path):
    role = Role.from_yaml(sample_role_path, org_id="test-org")
    from ai_recruiter.models import CostBreakdown, Evaluation, EvaluationStatus

    ev = Evaluation(
        org_id="test-org",
        evaluation_id="empty",
        role_id=role.role_id,
        status=EvaluationStatus.completed,
    )
    md = render_markdown(
        role=role, evaluation=ev, finalists=[], bias_report=None, cost=CostBreakdown()
    )
    assert "No qualified" in md
