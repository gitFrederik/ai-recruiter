"""Pairwise tournament + Bradley-Terry ranking.

We use Swiss-style pairings (each candidate plays ~log2(N)+1 opponents matched
by current standing) instead of a full round-robin. For 10 candidates that's
~25 LLM calls vs 45 — same ranking quality, ~45% cheaper. See ADR-0001.
"""

from __future__ import annotations

import asyncio
import math
import random
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, ConfigDict

from ai_recruiter.llm import LLMClient
from ai_recruiter.llm.prompts import render as render_prompt
from ai_recruiter.models import Applicant, PairwiseMatch, Role, RubricResult, TournamentResult


class _PairwiseDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    winner_id: str
    rationale: str


@dataclass
class _Standing:
    applicant_id: str
    wins: float = 0.0
    losses: float = 0.0
    matches: int = 0

    @property
    def score(self) -> float:
        return self.wins - 0.5 * self.losses


def _system_prompt() -> str:
    return render_prompt("pairwise_judge.v1.j2")


def _user_prompt(
    a: Applicant, b: Applicant, role: Role, ar: RubricResult, br: RubricResult
) -> str:
    return (
        "<a_id>" + a.applicant_id + "</a_id>\n"
        "<b_id>" + b.applicant_id + "</b_id>\n"
        "<role_title>" + role.title + "</role_title>\n"
        "<rubric>"
        + ", ".join(f"{c.name}(w={c.weight})" for c in role.rubric)
        + "</rubric>\n"
        "<a_overall>" + f"{ar.overall_score:.2f}" + "</a_overall>\n"
        "<b_overall>" + f"{br.overall_score:.2f}" + "</b_overall>\n"
        "<a_summary>" + ar.summary + "</a_summary>\n"
        "<b_summary>" + br.summary + "</b_summary>\n"
        "<a_resume>\n" + a.raw_text[:3500] + "\n</a_resume>\n"
        "<b_resume>\n" + b.raw_text[:3500] + "\n</b_resume>\n"
    )


async def _judge(
    a: Applicant,
    b: Applicant,
    role: Role,
    ar: RubricResult,
    br: RubricResult,
    *,
    llm: LLMClient,
) -> PairwiseMatch:
    system = _system_prompt()
    user = _user_prompt(a, b, role, ar, br)
    decision, _ = await llm.run_structured(
        response_model=_PairwiseDecision,
        system=system,
        user=user,
        prompt_version="pairwise_judge.v1",
    )
    winner = decision.winner_id
    valid = {a.applicant_id, b.applicant_id, "tie"}
    if winner not in valid:
        # Coerce to closest deterministic decision: pick higher rubric overall.
        winner = (
            a.applicant_id if ar.overall_score >= br.overall_score else b.applicant_id
        )
    return PairwiseMatch(
        a_id=a.applicant_id, b_id=b.applicant_id, winner_id=winner, rationale=decision.rationale
    )


def _swiss_rounds(n: int) -> int:
    """Standard Swiss heuristic: log2(N) + 1 rounds."""
    if n <= 1:
        return 0
    return max(1, math.ceil(math.log2(n)) + 1)


def _pair_round(
    standings: list[_Standing], played: set[frozenset[str]]
) -> list[tuple[str, str]]:
    """Pair candidates for one Swiss round, matching nearest standings."""
    sorted_st = sorted(standings, key=lambda s: (-s.score, s.applicant_id))
    pairs: list[tuple[str, str]] = []
    used: set[str] = set()
    for i, st in enumerate(sorted_st):
        if st.applicant_id in used:
            continue
        for other in sorted_st[i + 1 :]:
            if other.applicant_id in used:
                continue
            if frozenset({st.applicant_id, other.applicant_id}) in played:
                continue
            pairs.append((st.applicant_id, other.applicant_id))
            used.add(st.applicant_id)
            used.add(other.applicant_id)
            break
    return pairs


def bradley_terry(matches: list[PairwiseMatch], ids: list[str]) -> dict[str, float]:
    """Iterative MLE for Bradley-Terry strengths (Hunter's MM algorithm)."""
    if not ids:
        return {}
    if len(ids) == 1:
        return {ids[0]: 1.0}
    idx = {a: i for i, a in enumerate(ids)}
    n = len(ids)
    wins = np.zeros((n, n))
    for m in matches:
        if m.winner_id == "tie":
            wins[idx[m.a_id], idx[m.b_id]] += 0.5
            wins[idx[m.b_id], idx[m.a_id]] += 0.5
        elif m.winner_id == m.a_id:
            wins[idx[m.a_id], idx[m.b_id]] += 1.0
        elif m.winner_id == m.b_id:
            wins[idx[m.b_id], idx[m.a_id]] += 1.0

    strengths = np.ones(n)
    for _ in range(200):
        new = np.zeros(n)
        for i in range(n):
            num = float(wins[i].sum())
            denom = 0.0
            for j in range(n):
                if i == j:
                    continue
                games = wins[i, j] + wins[j, i]
                if games > 0:
                    denom += games / (strengths[i] + strengths[j])
            new[i] = num / denom if denom > 1e-12 else strengths[i]
        new = new / new.sum() * n  # normalize
        if np.allclose(new, strengths, atol=1e-6):
            strengths = new
            break
        strengths = new

    return {ids[i]: float(strengths[i]) for i in range(n)}


async def run_tournament(
    applicants: list[Applicant],
    role: Role,
    rubric_results: list[RubricResult],
    *,
    llm: LLMClient,
    top_k: int = 10,
    seed: int = 0,
) -> TournamentResult:
    """Swiss tournament across the top-k by overall_score, then Bradley-Terry rank."""
    rng = random.Random(seed)
    by_id = {a.applicant_id: a for a in applicants}
    rubric_by_id = {r.applicant_id: r for r in rubric_results}

    # Take top-k by initial rubric score (with shuffle to break ties deterministically)
    contenders = sorted(
        rubric_results,
        key=lambda r: (-r.overall_score, r.applicant_id),
    )[:top_k]
    ids = [r.applicant_id for r in contenders]

    if len(ids) < 2:
        return TournamentResult(matches=[], bt_strengths={i: 1.0 for i in ids}, ranking=ids)

    standings = {i: _Standing(applicant_id=i) for i in ids}
    played: set[frozenset[str]] = set()
    matches: list[PairwiseMatch] = []
    rounds = _swiss_rounds(len(ids))

    for _ in range(rounds):
        # Tiebreak: small jitter on score so equal-standing candidates pair fresh.
        jittered = [
            _Standing(
                applicant_id=s.applicant_id,
                wins=s.wins + rng.uniform(0, 1e-6),
                losses=s.losses,
                matches=s.matches,
            )
            for s in standings.values()
        ]
        round_pairs = _pair_round(jittered, played)
        if not round_pairs:
            break
        # Run all matches in this round in parallel.
        coros = [
            _judge(
                by_id[a],
                by_id[b],
                role,
                rubric_by_id[a],
                rubric_by_id[b],
                llm=llm,
            )
            for a, b in round_pairs
        ]
        results = await asyncio.gather(*coros)
        for m in results:
            matches.append(m)
            played.add(frozenset({m.a_id, m.b_id}))
            sa = standings[m.a_id]
            sb = standings[m.b_id]
            sa.matches += 1
            sb.matches += 1
            if m.winner_id == "tie":
                sa.wins += 0.5
                sb.wins += 0.5
            elif m.winner_id == m.a_id:
                sa.wins += 1
                sb.losses += 1
            else:
                sb.wins += 1
                sa.losses += 1

    strengths = bradley_terry(matches, ids)
    ranking = sorted(ids, key=lambda i: -strengths.get(i, 0.0))
    return TournamentResult(matches=matches, bt_strengths=strengths, ranking=ranking)
