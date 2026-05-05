"""Async Anthropic client wrapper.

Public surface: `LLMClient.run_structured(...)`. Handles:
  - structured outputs via `output_config.format` (JSON Schema mode)
  - Pydantic validation + evidence-citation enforcement with one retry
  - prompt caching (`cache_control: {type: "ephemeral"}`) on stable system text
  - local content-hash cache (free re-runs of demo/tests)
  - cost tracking + per-call audit log
  - stub mode for offline runs (`LLM_MODE=stub`)
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, TypeVar

from anthropic import APIStatusError, AsyncAnthropic
from pydantic import BaseModel

from ai_recruiter.config import get_settings
from ai_recruiter.storage import CallLogRepository, session_scope

from . import stub as stub_module
from .cache import cache_get, cache_key, cache_put
from .cost import CallUsage, CostTracker, usd_for_call
from .structured import (
    StructuredOutputError,
    parse_payload,
    schema_for,
    validate_evidence,
)

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)



class LLMClient:
    """One instance per evaluation run. Carries the org_id + cost tracker."""

    def __init__(
        self,
        *,
        org_id: str,
        evaluation_id: str | None = None,
        cost_tracker: CostTracker | None = None,
    ) -> None:
        self.settings = get_settings()
        self.org_id = org_id
        self.evaluation_id = evaluation_id
        self.cost = cost_tracker or CostTracker()
        self._anthropic: AsyncAnthropic | None = None

    @property
    def anthropic(self) -> AsyncAnthropic:
        if self._anthropic is None:
            self._anthropic = AsyncAnthropic(
                api_key=self.settings.anthropic_api_key,
                max_retries=self.settings.llm_max_retries,
            )
        return self._anthropic

    async def run_structured(
        self,
        *,
        response_model: type[T],
        system: str,
        user: str,
        prompt_version: str,
        model: str | None = None,
        evidence_source: str | None = None,
        max_tokens: int = 4000,
        cache_system: bool = True,
    ) -> tuple[T, CallUsage]:
        """Run a structured-output call.

        Args:
            response_model: Pydantic model the response must conform to.
            system: Stable system prompt (good cache target).
            user: Per-call user prompt.
            prompt_version: Semver-like tag for the prompt template.
            model: Model id; defaults to settings.llm_model_primary.
            evidence_source: If provided, every `quote` field in the response
                must appear verbatim in this text. Retries once on miss.
            max_tokens: Output cap.
            cache_system: Apply Anthropic prompt-caching breakpoint to system.
        """
        model = model or self.settings.llm_model_primary
        schema_name = response_model.__name__

        # 1. Local content-hash cache — free re-runs.
        messages_payload = [{"role": "user", "content": user}]
        key = cache_key(
            model=model,
            prompt_version=prompt_version,
            system=system,
            messages=messages_payload,
            schema_name=schema_name,
        )
        if self.settings.llm_cache_enabled:
            cached = await cache_get(self.org_id, key)
            if cached is not None:
                payload = cached["payload"]
                obj = parse_payload(payload, response_model)
                usage = CallUsage(
                    model=model,
                    input_tokens=cached.get("input_tokens", 0),
                    output_tokens=cached.get("output_tokens", 0),
                    cache_hit=True,
                )
                self.cost.record(usage)
                await self._log_call(model, prompt_version, usage)
                return obj, usage

        # 2. Stub mode — deterministic, no API call.
        if self.settings.llm_mode == "stub":
            payload = stub_module.stub_response(prompt_version, system, user)
            obj, usage = await self._finalize(
                payload=payload,
                response_model=response_model,
                evidence_source=evidence_source,
                model=model,
                prompt_version=prompt_version,
                cache_key_=key,
                input_tokens=len(user) // 4,  # rough char/4 estimate
                output_tokens=len(json.dumps(payload)) // 4,
                cache_read_tokens=0,
                cache_creation_tokens=0,
                latency_ms=0.0,
                source_user=user,
                source_system=system,
                retry_attempted=False,
            )
            return obj, usage

        # 3. Real API call.
        return await self._run_real(
            response_model=response_model,
            system=system,
            user=user,
            prompt_version=prompt_version,
            model=model,
            evidence_source=evidence_source,
            max_tokens=max_tokens,
            cache_system=cache_system,
            cache_key_=key,
            schema_name=schema_name,
        )

    async def _run_real(
        self,
        *,
        response_model: type[T],
        system: str,
        user: str,
        prompt_version: str,
        model: str,
        evidence_source: str | None,
        max_tokens: int,
        cache_system: bool,
        cache_key_: str,
        schema_name: str,
    ) -> tuple[T, CallUsage]:
        if not self.settings.anthropic_api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Either set it, or run with LLM_MODE=stub."
            )

        schema = schema_for(response_model)
        system_blocks = self._build_system_blocks(system, cache_system)

        async def _call(extra_user: str | None = None) -> dict[str, Any]:
            messages = [{"role": "user", "content": user}]
            if extra_user:
                messages.append({"role": "user", "content": extra_user})
            kwargs: dict[str, Any] = {
                "model": model,
                "max_tokens": max_tokens,
                "system": system_blocks,
                "messages": messages,
                "output_config": {
                    "format": {
                        "type": "json_schema",
                        "name": schema_name,
                        "schema": schema,
                    }
                },
            }
            t0 = time.perf_counter()
            try:
                resp = await self.anthropic.messages.create(**kwargs)
            except APIStatusError as e:
                logger.warning("Anthropic API error: %s", e)
                raise
            latency_ms = (time.perf_counter() - t0) * 1000
            text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            payload = json.loads(text) if text else {}
            return {
                "payload": payload,
                "usage": resp.usage,
                "latency_ms": latency_ms,
            }

        # First try
        result = await _call()
        payload = result["payload"]
        usage = result["usage"]
        latency_ms = result["latency_ms"]
        retry_attempted = False

        # Evidence check + one retry on hallucinated quotes
        if evidence_source:
            unsupported = validate_evidence(payload, evidence_source)
            if unsupported:
                retry_attempted = True
                feedback = (
                    "Your prior response cited quotes that don't appear verbatim in the "
                    "resume: "
                    + json.dumps(unsupported[:3])
                    + ". Re-issue your structured output. Every `quote` field MUST be a "
                    "verbatim substring of the resume text. If you cannot find a "
                    "supporting quote, lower the score and explain in the rationale."
                )
                result2 = await _call(extra_user=feedback)
                payload = result2["payload"]
                usage = result2["usage"]
                latency_ms += result2["latency_ms"]

        obj, call_usage = await self._finalize(
            payload=payload,
            response_model=response_model,
            evidence_source=evidence_source,
            model=model,
            prompt_version=prompt_version,
            cache_key_=cache_key_,
            input_tokens=getattr(usage, "input_tokens", 0),
            output_tokens=getattr(usage, "output_tokens", 0),
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_creation_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            latency_ms=latency_ms,
            source_user=user,
            source_system=system,
            retry_attempted=retry_attempted,
        )
        return obj, call_usage

    def _build_system_blocks(self, system: str, cache_system: bool) -> list[dict[str, Any]]:
        """Build the `system` payload with an ephemeral cache breakpoint.

        Cache only applies if the rendered system text exceeds the model's
        minimum cacheable size (~2K-4K tokens). For shorter system prompts the
        breakpoint is harmless — Anthropic just won't cache.
        """
        block: dict[str, Any] = {"type": "text", "text": system}
        if cache_system:
            block["cache_control"] = {"type": "ephemeral"}
        return [block]

    async def _finalize(
        self,
        *,
        payload: dict[str, Any],
        response_model: type[T],
        evidence_source: str | None,
        model: str,
        prompt_version: str,
        cache_key_: str,
        input_tokens: int,
        output_tokens: int,
        cache_read_tokens: int = 0,
        cache_creation_tokens: int = 0,
        latency_ms: float,
        source_user: str,
        source_system: str,
        retry_attempted: bool,
    ) -> tuple[T, CallUsage]:
        # Validate. If unsupported quotes survived a retry, raise rather than
        # silently let hallucinations through.
        if evidence_source:
            unsupported = validate_evidence(payload, evidence_source)
            if unsupported and retry_attempted:
                raise StructuredOutputError(
                    f"Evidence retry failed: still {len(unsupported)} unsupported quotes."
                )

        try:
            obj = parse_payload(payload, response_model)
        except StructuredOutputError:
            raise

        usage = CallUsage(
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
            cache_creation_tokens=cache_creation_tokens,
            latency_ms=latency_ms,
            cache_hit=False,
        )
        self.cost.record(usage)

        if self.settings.llm_cache_enabled:
            await cache_put(
                self.org_id,
                cache_key_,
                {
                    "payload": payload,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                },
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        await self._log_call(model, prompt_version, usage)
        return obj, usage

    async def _log_call(
        self, model: str, prompt_version: str, usage: CallUsage
    ) -> None:
        async with session_scope() as session:
            await CallLogRepository(session).record(
                org_id=self.org_id,
                evaluation_id=self.evaluation_id,
                model=model,
                prompt_version=prompt_version,
                cache_hit=usage.cache_hit,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                latency_ms=usage.latency_ms,
                usd=usage.usd,
            )


__all__ = ["CostTracker", "LLMClient", "usd_for_call"]
