"""Deterministic stub responses so the demo runs without an API key.

Maps prompt_version → handler that takes the rendered user message and returns
a Pydantic-shaped dict. Handlers are intentionally simple — they read role +
applicant data from the prompt and produce plausible structured output.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

# Stub handlers register themselves keyed by prompt_version.
StubHandler = Callable[[str, str], dict[str, Any]]
_STUBS: dict[str, StubHandler] = {}


def register(prompt_version: str) -> Callable[[StubHandler], StubHandler]:
    def deco(fn: StubHandler) -> StubHandler:
        _STUBS[prompt_version] = fn
        return fn

    return deco


def get(prompt_version: str) -> StubHandler | None:
    return _STUBS.get(prompt_version)


def _extract_quote(text: str, fallback: str = "Experience listed in resume.") -> str:
    """Pick the first non-trivial line in the resume as a citation."""
    for line in text.splitlines():
        stripped = line.strip()
        if len(stripped) >= 30 and not stripped.startswith("#"):
            return stripped[:300]
    return fallback


def _extract_resume_block(prompt: str) -> str:
    """Extract whatever the prompt labelled as the resume body."""
    match = re.search(r"<resume>(.*?)</resume>", prompt, flags=re.DOTALL)
    return match.group(1).strip() if match else prompt


def _extract_criteria(prompt: str) -> list[str]:
    """Pull rubric criterion names out of the prompt's `name: <x>` lines."""
    match = re.search(r"<criteria>(.*?)</criteria>", prompt, flags=re.DOTALL)
    if not match:
        return ["overall"]
    names = re.findall(r"name:\s*(\S+)", match.group(1))
    return names or ["overall"]


def _stable_score(seed: str, *, low: float = 5.5, high: float = 9.0) -> float:
    """Deterministic float in [low, high] from a string seed."""
    h = sum(ord(c) for c in seed) % 1000
    span = high - low
    return round(low + (h / 1000) * span, 2)


@register("rubric_score.v1")
def _rubric(prompt: str, system: str) -> dict[str, Any]:
    resume = _extract_resume_block(prompt)
    criteria = _extract_criteria(prompt)
    quote = _extract_quote(resume)
    name_match = re.search(r"<applicant_name>(.*?)</applicant_name>", prompt)
    name = name_match.group(1).strip() if name_match else "candidate"
    aid = re.search(r"<applicant_id>(.*?)</applicant_id>", prompt)
    rid = re.search(r"<role_id>(.*?)</role_id>", prompt)

    criterion_scores: list[dict[str, Any]] = []
    for c in criteria:
        criterion_scores.append(
            {
                "criterion": c,
                "score": _stable_score(name + c),
                "rationale": f"Resume content shows alignment with {c}.",
                "evidence": [{"quote": quote, "relevance": f"Demonstrates {c}."}],
                "weight": 1.0,
            }
        )
    scores: list[float] = [float(cs["score"]) for cs in criterion_scores]
    overall = round(sum(scores) / max(len(scores), 1), 2)
    return {
        "applicant_id": aid.group(1).strip() if aid else "unknown",
        "role_id": rid.group(1).strip() if rid else "unknown",
        "criterion_scores": criterion_scores,
        "overall_score": overall,
        "summary": f"{name} shows balanced alignment across the rubric.",
        "strengths": [f"Strong signal for {criteria[0]}"] if criteria else [],
        "risks": ["Limited evidence in employment history depth"],
    }


@register("pairwise_judge.v1")
def _pairwise(prompt: str, system: str) -> dict[str, Any]:
    a_match = re.search(r"<a_id>(.*?)</a_id>", prompt)
    b_match = re.search(r"<b_id>(.*?)</b_id>", prompt)
    a_id = a_match.group(1).strip() if a_match else "a"
    b_id = b_match.group(1).strip() if b_match else "b"
    # Deterministic ordering by id hash (avoids alphabetical bias).
    winner = a_id if hash((a_id, b_id)) % 2 == 0 else b_id
    return {
        "winner_id": winner,
        "rationale": f"{winner} demonstrates stronger alignment on the highest-weighted criteria.",
    }


@register("redact.v1")
def _redact(prompt: str, system: str) -> dict[str, Any]:
    resume = _extract_resume_block(prompt)
    redacted = re.sub(r"\b[A-Z][a-z]+\s[A-Z][a-z]+\b", "[REDACTED_NAME]", resume)
    redacted = re.sub(
        r"\b(?:he|she|him|her|his|hers)\b", "they", redacted, flags=re.IGNORECASE
    )
    return {"redacted_text": redacted}


@register("interview_kit.v1")
def _kit(prompt: str, system: str) -> dict[str, Any]:
    weakest_match = re.findall(r"<weakest>(.*?)</weakest>", prompt, flags=re.DOTALL)
    weakest = [w.strip() for w in weakest_match] or ["overall"]
    questions = [
        f"Walk me through a project where {w} was the central challenge — what did you do?"
        for w in weakest
    ]
    questions.append("What would you optimize first if you joined this team next week?")
    return {"questions": questions}


@register("parse_fallback.v1")
def _parse(prompt: str, system: str) -> dict[str, Any]:
    """Stub for LLM resume-parsing fallback."""
    raw = _extract_resume_block(prompt)
    return {
        "name": "Stubbed Candidate",
        "email": None,
        "skills": ["python", "aws"],
        "years_experience": 5.0,
        "summary": raw[:200],
    }


def stub_response(prompt_version: str, system: str, user: str) -> dict[str, Any]:
    handler = get(prompt_version)
    if handler is None:
        raise KeyError(f"no stub registered for prompt_version={prompt_version!r}")
    out = handler(user, system)
    # Round-trip JSON to mimic real serialization.
    result: dict[str, Any] = json.loads(json.dumps(out))
    return result
