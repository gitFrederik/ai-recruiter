"""Markdown report rendering."""

from __future__ import annotations

from ai_recruiter.models import (
    BiasReport,
    CandidateOutcome,
    CostBreakdown,
    CriterionScore,
    Evaluation,
    Role,
)


def _format_evidence(scores: list[CriterionScore], max_per_criterion: int = 1) -> str:
    lines: list[str] = []
    for cs in scores:
        ev = cs.evidence[:max_per_criterion]
        for e in ev:
            lines.append(f"  > _\"{e.quote.strip()[:200]}\"_ — {e.relevance.strip()}")
    return "\n".join(lines)


def render_markdown(
    *,
    role: Role,
    evaluation: Evaluation,
    finalists: list[CandidateOutcome],
    bias_report: BiasReport | None,
    cost: CostBreakdown,
) -> str:
    lines: list[str] = []
    lines.append(f"# Hiring brief — {role.title}")
    lines.append("")
    lines.append(f"**Evaluation:** `{evaluation.evaluation_id}`")
    lines.append(f"**Role:** `{role.role_id}` ({role.seniority or 'unspecified'} · {role.department or 'n/a'})")
    lines.append(f"**Status:** {evaluation.status.value}")
    lines.append(f"**Cost:** ${cost.usd:.4f} ({cost.input_tokens} input + {cost.output_tokens} output tokens)")
    lines.append("")

    if not finalists:
        lines.append("> No qualified finalists. Consider relaxing hard filters.")
        return "\n".join(lines)

    top = finalists[0]
    lines.append("## Recommendation")
    lines.append("")
    lines.append(
        f"**{top.name}** is the strongest candidate (rubric {top.rubric.overall_score:.1f}/10"
        + (f", BT strength {top.bt_strength:.3f}" if top.bt_strength is not None else "")
        + ")."
    )
    lines.append("")
    lines.append(top.rubric.summary)
    lines.append("")

    lines.append(f"## Top {len(finalists[:3])} Candidates")
    lines.append("")
    for f in finalists[:3]:
        lines.append(f"### {f.rank + 1}. {f.name}")
        lines.append("")
        lines.append(f"**Overall:** {f.rubric.overall_score:.2f}/10")
        if f.bt_strength is not None:
            lines.append(f"**Bradley-Terry strength:** {f.bt_strength:.3f}")
        lines.append("")
        lines.append(f"_{f.rubric.summary}_")
        lines.append("")
        lines.append("**Rubric breakdown:**")
        lines.append("")
        for cs in f.rubric.criterion_scores:
            lines.append(f"- **{cs.criterion}** ({cs.score:.1f}/10, weight {cs.weight}) — {cs.rationale}")
        lines.append("")
        if f.rubric.strengths:
            lines.append("**Strengths:** " + "; ".join(f.rubric.strengths))
        if f.rubric.risks:
            lines.append("**Risks:** " + "; ".join(f.rubric.risks))
        lines.append("")
        lines.append("**Evidence (verbatim from resume):**")
        lines.append("")
        lines.append(_format_evidence(f.rubric.criterion_scores))
        lines.append("")
        if f.interview_questions:
            lines.append("**Suggested interview questions:**")
            for q in f.interview_questions:
                lines.append(f"- {q}")
            lines.append("")

    if bias_report:
        lines.append("## Bias audit")
        lines.append("")
        lines.append(f"**Kendall τ (full vs redacted ranking):** {bias_report.kendall_tau:.3f}")
        lines.append("")
        lines.append(bias_report.notes)
        lines.append("")
        if bias_report.flagged_applicants:
            lines.append("**Flagged candidates:**")
            for aid in bias_report.flagged_applicants:
                rd = bias_report.rank_deltas.get(aid, 0)
                sd = bias_report.score_deltas.get(aid, 0.0)
                lines.append(f"- `{aid}` — rank Δ={rd:+d}, score Δ={sd:+.2f}")
            lines.append("")
        else:
            lines.append("No candidates exceeded the rank/score drift thresholds.")
            lines.append("")

    if cost.by_model:
        lines.append("## Cost breakdown")
        lines.append("")
        lines.append("| Model | Calls | Input tokens | Output tokens | USD |")
        lines.append("|---|---|---|---|---|")
        for model, slot in cost.by_model.items():
            lines.append(
                f"| `{model}` | {int(slot.get('calls', 0))} | "
                f"{int(slot.get('input_tokens', 0))} | "
                f"{int(slot.get('output_tokens', 0))} | "
                f"${slot.get('usd', 0):.4f} |"
            )
        lines.append("")

    return "\n".join(lines)
