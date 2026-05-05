"""Content-hash cache for LLM calls.

Distinct from Anthropic prompt caching (which lives server-side). This is a
local SQLite KV that returns the previous response verbatim for an identical
input — drives free re-runs of the demo and tests.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ai_recruiter.storage import CacheRepository, session_scope


def cache_key(
    *,
    model: str,
    prompt_version: str,
    system: str,
    messages: list[dict[str, Any]],
    schema_name: str,
) -> str:
    """Stable hash. Order-sensitive — match the request shape exactly."""
    blob = json.dumps(
        {
            "model": model,
            "prompt_version": prompt_version,
            "system": system,
            "messages": messages,
            "schema": schema_name,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


async def cache_get(org_id: str, key: str) -> dict[str, Any] | None:
    async with session_scope() as session:
        return await CacheRepository(session).get(org_id, key)


async def cache_put(
    org_id: str,
    key: str,
    response: dict[str, Any],
    *,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> None:
    async with session_scope() as session:
        await CacheRepository(session).put(
            org_id,
            key,
            response,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
