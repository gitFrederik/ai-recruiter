"""LLM client tests in stub mode: cache, evidence validation, structured outputs."""

from __future__ import annotations

import pytest
from pydantic import BaseModel, ConfigDict, Field

from ai_recruiter.llm import LLMClient
from ai_recruiter.llm.structured import (
    StructuredOutputError,
    parse_payload,
    schema_for,
    validate_evidence,
)
from ai_recruiter.models import RubricResult


class _Toy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    score: float = Field(ge=0, le=10)


@pytest.mark.asyncio
async def test_stub_round_trip(db, sample_resumes_dir):
    client = LLMClient(org_id="t1", evaluation_id="e1")
    user = (
        "<applicant_id>cand-1</applicant_id>\n"
        "<role_id>role-1</role_id>\n"
        "<applicant_name>Pat Smith</applicant_name>\n"
        "<resume>\nPython engineer with 7 years of experience\n</resume>\n"
        "<criteria>\n- name: skill_match\n  weight: 1.0\n  description: x\n</criteria>"
    )
    out, usage = await client.run_structured(
        response_model=RubricResult,
        system="be terse",
        user=user,
        prompt_version="rubric_score.v1",
    )
    assert out.applicant_id == "cand-1"
    assert out.role_id == "role-1"
    assert any(c.criterion == "skill_match" for c in out.criterion_scores)
    assert not usage.cache_hit


@pytest.mark.asyncio
async def test_local_cache_hits_on_second_call(db):
    client = LLMClient(org_id="t1")
    user = (
        "<applicant_id>x</applicant_id><role_id>y</role_id>"
        "<applicant_name>x</applicant_name><resume>z</resume>"
        "<criteria>- name: skill_match</criteria>"
    )
    _, usage1 = await client.run_structured(
        response_model=RubricResult,
        system="s",
        user=user,
        prompt_version="rubric_score.v1",
    )
    _, usage2 = await client.run_structured(
        response_model=RubricResult,
        system="s",
        user=user,
        prompt_version="rubric_score.v1",
    )
    assert not usage1.cache_hit
    assert usage2.cache_hit
    assert usage2.usd == 0.0


def test_schema_for_strips_unsupported():
    schema = schema_for(_Toy)
    # ge/le constraints become minimum/maximum which should be stripped
    score_schema = schema["properties"]["score"]
    assert "minimum" not in score_schema
    assert "maximum" not in score_schema
    assert schema["additionalProperties"] is False


def test_parse_payload_validates():
    obj = parse_payload({"name": "x", "score": 5}, _Toy)
    assert obj.name == "x"
    with pytest.raises(StructuredOutputError):
        parse_payload({"name": "x"}, _Toy)


def test_validate_evidence_rejects_unsupported_quotes():
    payload = {
        "criterion_scores": [
            {"evidence": [{"quote": "not in source", "relevance": "x"}]},
            {"evidence": [{"quote": "this exists", "relevance": "x"}]},
        ]
    }
    src = "this exists in the source text"
    bad = validate_evidence(payload, src)
    assert bad == ["not in source"]
