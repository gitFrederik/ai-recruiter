"""Token + USD cost tracking. Pricing is per the Anthropic catalog (cached 2026-04)."""

from __future__ import annotations

from dataclasses import dataclass, field

# USD per 1M tokens. Source: shared/models.md in the claude-api skill.
PRICE_USD_PER_MTOK: dict[str, dict[str, float]] = {
    "claude-opus-4-7": {"input": 5.00, "output": 25.00},
    "claude-opus-4-6": {"input": 5.00, "output": 25.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00},
    "claude-haiku-4-5-20251001": {"input": 1.00, "output": 5.00},
}

# Multipliers per the Anthropic prompt-caching docs.
CACHE_READ_MULTIPLIER = 0.10  # cache reads are ~10% of normal input cost
CACHE_WRITE_MULTIPLIER = 1.25  # 5-minute TTL writes are ~125% of normal


def _normalize_model(model: str) -> str:
    """Map full IDs to their alias for pricing lookup."""
    return model.split("-2025", maxsplit=1)[0].split("-2026", maxsplit=1)[0]


def usd_for_call(
    model: str,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_creation_tokens: int = 0,
) -> float:
    key = _normalize_model(model)
    if key not in PRICE_USD_PER_MTOK:
        return 0.0
    rates = PRICE_USD_PER_MTOK[key]
    in_rate = rates["input"] / 1_000_000
    out_rate = rates["output"] / 1_000_000
    return (
        input_tokens * in_rate
        + output_tokens * out_rate
        + cache_read_tokens * in_rate * CACHE_READ_MULTIPLIER
        + cache_creation_tokens * in_rate * CACHE_WRITE_MULTIPLIER
    )


@dataclass
class CallUsage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    latency_ms: float = 0.0
    cache_hit: bool = False  # local content-hash cache (separate from prompt-caching)

    @property
    def usd(self) -> float:
        if self.cache_hit:
            return 0.0
        return usd_for_call(
            self.model,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            cache_read_tokens=self.cache_read_tokens,
            cache_creation_tokens=self.cache_creation_tokens,
        )


@dataclass
class CostTracker:
    """Aggregates usage across an evaluation run. Per-evaluation instance."""

    calls: list[CallUsage] = field(default_factory=list)

    def record(self, usage: CallUsage) -> None:
        self.calls.append(usage)

    @property
    def input_tokens(self) -> int:
        return sum(c.input_tokens for c in self.calls)

    @property
    def output_tokens(self) -> int:
        return sum(c.output_tokens for c in self.calls)

    @property
    def cache_read_tokens(self) -> int:
        return sum(c.cache_read_tokens for c in self.calls)

    @property
    def cache_creation_tokens(self) -> int:
        return sum(c.cache_creation_tokens for c in self.calls)

    @property
    def usd(self) -> float:
        return sum(c.usd for c in self.calls)

    def by_model(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for c in self.calls:
            slot = out.setdefault(
                c.model,
                {"input_tokens": 0, "output_tokens": 0, "calls": 0, "usd": 0.0},
            )
            slot["input_tokens"] += c.input_tokens
            slot["output_tokens"] += c.output_tokens
            slot["calls"] += 1
            slot["usd"] += c.usd
        return out
