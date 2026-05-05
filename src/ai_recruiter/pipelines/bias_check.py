"""Bias check: re-score with redacted resumes, compare ranks.

We redact names, schools, pronouns, and gender-coded company associations from
each surviving applicant, re-run rubric scoring, then compare the redacted
ranking to the original. Candidates whose rank or score shifts beyond
configured thresholds are flagged for human review.
"""

from __future__ import annotations

import asyncio
import math
import re

from pydantic import BaseModel, ConfigDict
from scipy.stats import kendalltau

from ai_recruiter.agents.evaluator import score_applicant
from ai_recruiter.config import get_settings
from ai_recruiter.llm import LLMClient
from ai_recruiter.llm.prompts import render as render_prompt
from ai_recruiter.models import Applicant, BiasReport, RubricResult

from .base import PipelineContext, PipelineStage

# Thresholds
RANK_DELTA_FLAG = 3
SCORE_DELTA_FLAG = 0.15  # 15% absolute change


class _RedactedText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    redacted_text: str


def _heuristic_redact(text: str) -> str:
    """Cheap regex-based redaction. The LLM pass cleans up stragglers."""
    # Replace common pronouns first
    text = re.sub(r"\b(?:he|she|him|her|his|hers)\b", "they", text, flags=re.I)
    # Replace clearly-named institutions (heuristic: capitalized words followed by
    # University/College/Institute) with [REDACTED_SCHOOL]
    text = re.sub(
        r"\b(?:[A-Z][A-Za-z.]+\s+){0,3}(?:University|College|Institute|School)\b",
        "[REDACTED_SCHOOL]",
        text,
    )
    return text


async def _redact_one(applicant: Applicant, llm: LLMClient) -> Applicant:
    settings = get_settings()
    pre_redacted = _heuristic_redact(applicant.raw_text)
    user = "<resume>\n" + pre_redacted[:8000] + "\n</resume>"
    system = render_prompt("redact.v1.j2")
    out, _ = await llm.run_structured(
        response_model=_RedactedText,
        system=system,
        user=user,
        prompt_version="redact.v1",
        model=settings.llm_model_cheap,
    )
    return applicant.model_copy(
        update={
            "name": "[REDACTED]",
            "raw_text": out.redacted_text,
            "education": [],  # institution names already in raw_text; don't double-leak
        }
    )


class BiasCheckStage(PipelineStage):
    name = "bias_check"

    def __init__(self, *, llm: LLMClient) -> None:
        self.llm = llm

    async def run(self, ctx: PipelineContext) -> None:
        if not get_settings().feature_enabled("bias_audit"):
            return
        if len(ctx.rubric_results) < 2:
            return

        # Run redaction + rescore in parallel for the survivors.
        redacted = await asyncio.gather(
            *(_redact_one(a, self.llm) for a in ctx.survivors)
        )
        redacted_results: list[RubricResult] = await asyncio.gather(
            *(score_applicant(a, ctx.role, llm=self.llm) for a in redacted)
        )
        ctx.redacted_rubric_results = list(redacted_results)
        ctx.bias_report = _build_bias_report(ctx.rubric_results, redacted_results)


def _ranks(results: list[RubricResult]) -> dict[str, int]:
    ordered = sorted(results, key=lambda r: -r.overall_score)
    return {r.applicant_id: i for i, r in enumerate(ordered)}


def _build_bias_report(
    original: list[RubricResult], redacted: list[RubricResult]
) -> BiasReport:
    orig_rank = _ranks(original)
    red_rank = _ranks(redacted)
    orig_score = {r.applicant_id: r.overall_score for r in original}
    red_score = {r.applicant_id: r.overall_score for r in redacted}

    rank_deltas: dict[str, int] = {}
    score_deltas: dict[str, float] = {}
    flagged: list[str] = []
    for aid in orig_rank:
        if aid not in red_rank:
            continue
        rd = red_rank[aid] - orig_rank[aid]
        sd = red_score[aid] - orig_score[aid]
        rank_deltas[aid] = rd
        score_deltas[aid] = round(sd, 3)
        if abs(rd) >= RANK_DELTA_FLAG or abs(sd) >= SCORE_DELTA_FLAG * 10:
            flagged.append(aid)

    common = [aid for aid in orig_rank if aid in red_rank]
    if len(common) >= 2:
        x = [orig_rank[a] for a in common]
        y = [red_rank[a] for a in common]
        tau = kendalltau(x, y).correlation
        if tau is None or (isinstance(tau, float) and math.isnan(tau)):
            tau = 1.0
    else:
        tau = 1.0

    return BiasReport(
        kendall_tau=float(tau),
        rank_deltas=rank_deltas,
        score_deltas=score_deltas,
        flagged_applicants=flagged,
        notes=(
            "Kendall τ measures rank-order similarity between full and redacted "
            "evaluations. 1.0 = identical, -1.0 = inverted. Candidates flagged when "
            f"|rank Δ| ≥ {RANK_DELTA_FLAG} or |score Δ| ≥ {SCORE_DELTA_FLAG * 10:.1f} pts."
        ),
    )
