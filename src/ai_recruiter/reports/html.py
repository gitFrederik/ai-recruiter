"""HTML report rendering. Self-contained file; no JS, minimal CSS."""

from __future__ import annotations

from html import escape

from ai_recruiter.models import (
    BiasReport,
    CandidateOutcome,
    CostBreakdown,
    Evaluation,
    Role,
)

_CSS = """
body { font: 15px/1.55 -apple-system, system-ui, Segoe UI, Roboto, sans-serif;
       max-width: 920px; margin: 2rem auto; padding: 0 1.5rem; color: #212; }
h1 { border-bottom: 2px solid #ddd; padding-bottom: .4rem; }
h2 { margin-top: 2.5rem; color: #455; }
.card { border: 1px solid #d8d8e0; border-radius: 10px; padding: 1.25rem 1.5rem;
        margin: 1rem 0; box-shadow: 0 1px 2px rgba(0,0,0,0.03); }
.rank { display: inline-block; background: #2c4258; color: white; padding: .15rem .55rem;
        border-radius: 4px; font-size: .85em; margin-right: .4rem; }
.score { font-size: 1.4em; font-weight: 600; color: #2c4258; }
.score-bar { background: #eef0f4; height: 8px; border-radius: 4px; margin: .25rem 0 .6rem; }
.score-fill { background: linear-gradient(90deg, #5a8eb8, #2c4258); height: 100%; border-radius: 4px; }
.evidence { background: #fafbff; border-left: 3px solid #94a3b8; padding: .5rem .9rem; margin: .35rem 0;
            font-style: italic; color: #444; font-size: .9em; }
.crit { display: grid; grid-template-columns: 200px 1fr 60px; gap: .75rem; align-items: center;
        margin: .35rem 0; }
.crit-name { font-weight: 600; color: #344; }
.questions { background: #fffaef; border-radius: 6px; padding: .85rem 1.1rem; margin-top: .75rem; }
.questions ul { margin: .25rem 0; padding-left: 1.25rem; }
.flag { color: #b94545; font-weight: 600; }
table { border-collapse: collapse; width: 100%; margin: .8rem 0; }
th, td { border: 1px solid #ddd; padding: .4rem .7rem; text-align: left; font-size: .9em; }
th { background: #f5f6fa; }
.tau { font-size: 1.1em; font-weight: 600; }
.muted { color: #667; font-size: .9em; }
"""


def render_html(
    *,
    role: Role,
    evaluation: Evaluation,
    finalists: list[CandidateOutcome],
    bias_report: BiasReport | None,
    cost: CostBreakdown,
) -> str:
    parts: list[str] = []
    parts.append("<!doctype html><html><head><meta charset='utf-8'>")
    parts.append(f"<title>Hiring brief — {escape(role.title)}</title>")
    parts.append(f"<style>{_CSS}</style></head><body>")
    parts.append(f"<h1>Hiring brief — {escape(role.title)}</h1>")
    parts.append(
        f"<p class='muted'>Evaluation <code>{escape(evaluation.evaluation_id)}</code> · "
        f"role <code>{escape(role.role_id)}</code> · "
        f"status <strong>{evaluation.status.value}</strong> · "
        f"cost <strong>${cost.usd:.4f}</strong></p>"
    )

    if not finalists:
        parts.append("<p>No qualified finalists. Consider relaxing the hard filter.</p>")
        parts.append("</body></html>")
        return "".join(parts)

    top = finalists[0]
    parts.append("<h2>Recommendation</h2>")
    parts.append(
        f"<p><strong>{escape(top.name)}</strong> is the strongest candidate "
        f"(rubric {top.rubric.overall_score:.1f}/10"
        + (f", BT strength {top.bt_strength:.3f}" if top.bt_strength is not None else "")
        + f"). {escape(top.rubric.summary)}</p>"
    )

    parts.append(f"<h2>Top {len(finalists[:3])} candidates</h2>")
    for f in finalists[:3]:
        parts.append("<div class='card'>")
        parts.append(
            f"<h3><span class='rank'>#{f.rank + 1}</span>{escape(f.name)} "
            f"<span class='score'>{f.rubric.overall_score:.2f}</span></h3>"
        )
        parts.append(f"<p>{escape(f.rubric.summary)}</p>")
        parts.append("<h4>Rubric breakdown</h4>")
        for cs in f.rubric.criterion_scores:
            pct = max(0, min(100, cs.score * 10))
            parts.append("<div class='crit'>")
            parts.append(f"<div class='crit-name'>{escape(cs.criterion)}</div>")
            parts.append(
                f"<div><div class='score-bar'><div class='score-fill' style='width:{pct}%'></div></div>"
                f"<div class='muted'>{escape(cs.rationale)}</div></div>"
            )
            parts.append(f"<div>{cs.score:.1f}/10</div>")
            parts.append("</div>")
            for ev in cs.evidence[:1]:
                parts.append(
                    f"<div class='evidence'>“{escape(ev.quote.strip()[:300])}” "
                    f"<span class='muted'>— {escape(ev.relevance.strip())}</span></div>"
                )
        if f.interview_questions:
            parts.append("<div class='questions'><h4>Suggested interview questions</h4><ul>")
            for q in f.interview_questions:
                parts.append(f"<li>{escape(q)}</li>")
            parts.append("</ul></div>")
        parts.append("</div>")

    if bias_report:
        parts.append("<h2>Bias audit</h2>")
        parts.append(
            f"<p>Kendall τ (original vs redacted ranking): "
            f"<span class='tau'>{bias_report.kendall_tau:.3f}</span></p>"
        )
        parts.append(f"<p class='muted'>{escape(bias_report.notes)}</p>")
        if bias_report.flagged_applicants:
            parts.append("<table><tr><th>Applicant</th><th>Rank Δ</th><th>Score Δ</th></tr>")
            for aid in bias_report.flagged_applicants:
                rd = bias_report.rank_deltas.get(aid, 0)
                sd = bias_report.score_deltas.get(aid, 0.0)
                parts.append(
                    f"<tr><td><span class='flag'>{escape(aid)}</span></td>"
                    f"<td>{rd:+d}</td><td>{sd:+.2f}</td></tr>"
                )
            parts.append("</table>")

    if cost.by_model:
        parts.append("<h2>Cost breakdown</h2>")
        parts.append("<table><tr><th>Model</th><th>Calls</th><th>Input</th><th>Output</th><th>USD</th></tr>")
        for model, slot in cost.by_model.items():
            parts.append(
                "<tr><td><code>" + escape(model) + "</code></td>"
                f"<td>{int(slot.get('calls', 0))}</td>"
                f"<td>{int(slot.get('input_tokens', 0))}</td>"
                f"<td>{int(slot.get('output_tokens', 0))}</td>"
                f"<td>${slot.get('usd', 0):.4f}</td></tr>"
            )
        parts.append("</table>")

    parts.append("</body></html>")
    return "".join(parts)
