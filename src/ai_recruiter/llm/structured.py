"""Structured LLM output with evidence-citation enforcement.

Pattern: pass a Pydantic-derived JSON schema as `output_config.format`. Parse
the returned text into the Pydantic model. If the response cites evidence,
verify each `quote` is a verbatim substring of the source — reject and retry
once on miss.
"""

from __future__ import annotations

import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


_WS_RE = re.compile(r"\s+")


def _normalize(text: str) -> str:
    return _WS_RE.sub(" ", text).strip().lower()


def _evidence_quotes(payload: Any) -> list[str]:
    """Walk the payload pulling out every `quote` field. Cheap and recursive."""
    quotes: list[str] = []
    if isinstance(payload, dict):
        for k, v in payload.items():
            if k == "quote" and isinstance(v, str):
                quotes.append(v)
            else:
                quotes.extend(_evidence_quotes(v))
    elif isinstance(payload, list):
        for item in payload:
            quotes.extend(_evidence_quotes(item))
    return quotes


def validate_evidence(payload: dict[str, Any], source_text: str) -> list[str]:
    """Return a list of unsupported quotes (empty list == clean)."""
    if not source_text:
        return []
    norm_source = _normalize(source_text)
    bad: list[str] = []
    for q in _evidence_quotes(payload):
        if _normalize(q) not in norm_source:
            bad.append(q)
    return bad


def schema_for(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema, scrubbed of fields the Anthropic schema dialect rejects.

    Anthropic structured-output schemas don't support `minLength`, `maxLength`,
    `minimum`, `maximum`, etc. We strip them — Pydantic still enforces them
    when we validate the response client-side.
    """
    schema = model.model_json_schema()
    cleaned: dict[str, Any] = _strip_unsupported(schema)
    return cleaned


_UNSUPPORTED_KEYS = {
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "minItems",
    "maxItems",
    "minProperties",
    "maxProperties",
    "pattern",
    "format",
}


def _strip_unsupported(node: Any) -> Any:
    if isinstance(node, dict):
        cleaned: dict[str, Any] = {}
        for k, v in node.items():
            if k in _UNSUPPORTED_KEYS:
                continue
            cleaned[k] = _strip_unsupported(v)
        # Anthropic structured outputs require additionalProperties: false on objects.
        if cleaned.get("type") == "object" and "additionalProperties" not in cleaned:
            cleaned["additionalProperties"] = False
        return cleaned
    if isinstance(node, list):
        return [_strip_unsupported(x) for x in node]
    return node


class StructuredOutputError(RuntimeError):
    """Raised when an LLM response cannot be coerced to the expected schema."""


def parse_payload(payload: dict[str, Any], model: type[T]) -> T:
    try:
        return model.model_validate(payload)
    except ValidationError as e:
        raise StructuredOutputError(f"Pydantic validation failed: {e}") from e
