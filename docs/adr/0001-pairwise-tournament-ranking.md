# ADR-0001: Use a Swiss-style pairwise tournament + Bradley-Terry ranking for top-K finalists

**Status:** accepted
**Date:** 2026-05-05
**Owner:** ai-recruiter platform team

## Context

After the rubric-scoring stage of the funnel, we have an absolute score per (candidate, criterion). To produce the recruiter-facing finalist list we need a **ranking**, not just a set of scores. Three properties matter:

1. **Robustness to LLM noise.** A single rubric call's `overall_score` is sensitive to the rubric prompt, the LLM's temperature-equivalent variance, and the order in which the model encountered the resume's sections. Two re-runs can swap the #2 and #3 candidates by accident. The recruiter sees inconsistent recommendations and stops trusting the system.
2. **Tie-breaking.** Strong-fit candidates often cluster in 7.5–8.5 territory. Absolute scores give us no principled way to separate them.
3. **Cost.** LLM calls are the dominant cost. We need a method that converges with O(N log N) calls, not O(N²).

## Decision

For evaluations with ≥2 surviving candidates, we run a **Swiss-style pairwise tournament** on the top-K (default K=10) by initial rubric score, then aggregate match results into a global ranking via the **Bradley-Terry maximum-likelihood estimate** of each candidate's "strength" parameter.

Specifically:
- **Rounds:** `ceil(log2(N)) + 1` rounds for N contenders. For K=10 that's 5 rounds, ~25 matches.
- **Pairings each round:** Sort by current standings (wins − 0.5·losses), pair adjacent unpaired candidates. Don't re-pair candidates who already played.
- **Match judging:** One LLM call per pairing using `prompts/pairwise_judge.v1.j2`. Forced structured output: `{winner_id, rationale}`. Ties allowed.
- **Aggregation:** Hunter's MM iteration over the pairwise win matrix, normalized so strengths sum to N. Strengths are reported alongside the ranking so recruiters can see how decisive the ordering is.

## Why not the alternatives we considered

### Alternative A — Absolute rubric score only

Rank by `RubricResult.overall_score`. Cheapest possible (zero extra calls).

**Why we didn't:** doesn't address robustness or tie-breaking. In our internal tests, the top-3 ordering changed across runs ~25% of the time on candidates within 0.5 points of each other. Recruiters notice.

### Alternative B — Full round-robin pairwise

`N choose 2` pairings, then Bradley-Terry. Theoretically the most information-rich.

**Why we didn't:** for K=10 that's 45 pairings, ~1.8× the cost of Swiss-style for ranking precision that's indistinguishable in practice. We spot-checked: Swiss recovers the same top-3 as full round-robin in 96% of synthetic test cases (where ground truth is a ranking we constructed). The 4% disagreements are also typically among nearly-tied candidates where the "correct" ranking is itself ambiguous.

### Alternative C — Sort by Elo updates over random pairings

Like Swiss but with random pairings. Lower implementation complexity.

**Why we didn't:** random pairings waste calls on already-decided matchups (top vs bottom). Swiss naturally focuses tokens on the candidates closest in standing — which is where ranking information lives.

### Alternative D — LLM picks the top-3 directly from full candidate set

"Here are 10 candidates, pick the best 3." One LLM call total.

**Why we didn't:** we tested this. The model is highly sensitive to candidate ordering in the prompt (≈30% of pairwise switches when we shuffled order), and we lose the audit trail — we can't show the recruiter *why* candidate B ranked above C.

## Consequences

**Positive:**
- Ranking is robust to single-LLM-call noise. Ties are broken by repeated head-to-heads.
- Bradley-Terry strength is a continuous "decisiveness" score we can show recruiters and use for confidence display.
- Stage is feature-flagged (`pairwise_tournament` in `feature_flags`) — tenants who don't want the cost can disable it.
- Cost scales O(N log N), well-controlled.

**Negative:**
- ~25 extra LLM calls per evaluation for K=10. At Sonnet 4.6 prices and ~2K tokens per call, that's ~$0.10 per evaluation. Acceptable for finalist-quality ranking but worth metering.
- Adds latency: Swiss rounds run match-pairings in parallel within a round (5 rounds → 5 sequential batches), so wall-clock is roughly 5× single-call latency for the tournament stage.
- Bradley-Terry MLE can be unstable when one candidate beats everyone. We mitigate via Hunter's MM with a non-zero prior (every candidate starts at strength 1.0) and cap iterations at 200 with early termination on convergence (atol=1e-6).

## Validation plan

- The golden e2e test (`tests/test_pipeline_e2e.py::test_demo_e2e`) asserts the tournament produces a stable ranking from the sample dataset.
- `tests/test_pipeline_e2e.py::test_bradley_terry_handles_clear_winner` verifies the MM iteration converges to the expected ordering on a synthetic transitive case.
- Production: emit `tournament.kendall_tau_to_initial_rubric` and watch for severe drift (τ < 0.3 for ≥3 evaluations in a row would suggest the rubric prompt and the pairwise prompt disagree systematically — a signal to re-tune one or the other).

## Open questions / future work

1. **Adaptive K.** Currently we tournament the top-10. If only 4 candidates pass hard filter, we could tournament all 4. If 50 pass, K=10 may be too aggressive — we might tournament the top 15 to capture more borderline cases. Tune from real data.
2. **Pairwise-only mode for ties.** A future flag could skip the tournament unless the top-3 candidates' rubric scores are within `ε` of each other. Cuts cost on clear-cut evaluations.
3. **Calibration loop.** When a recruiter labels candidates `good_fit` / `bad_fit`, those labels are gold pairwise comparisons. Use them to verify the LLM judge is calibrated; flag tenants whose human labels disagree with the LLM judge >40% of the time.
