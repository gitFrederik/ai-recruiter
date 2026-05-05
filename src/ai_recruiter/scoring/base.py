"""Pluggable scorer interface.

The default flow scores all rubric criteria in a single LLM call (cheap, coherent).
A scorer registered here can override the LLM's score for one criterion with a
deterministic computation — e.g. a hard skill-overlap count. Customers extend the
system by registering their own `BaseScorer` subclasses keyed by name.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from ai_recruiter.models import Applicant, CriterionScore, Evidence, Role, RubricCriterion


class BaseScorer(ABC):
    """Override the LLM's score for a single criterion."""

    name: ClassVar[str]

    @abstractmethod
    def score(
        self, applicant: Applicant, role: Role, criterion: RubricCriterion
    ) -> CriterionScore: ...


# Module-level registry. Plugins call `register_scorer(MyScorer)`.
SCORER_REGISTRY: dict[str, BaseScorer] = {}


def register_scorer(scorer: BaseScorer) -> None:
    SCORER_REGISTRY[scorer.name] = scorer


def get_scorer(name: str) -> BaseScorer | None:
    return SCORER_REGISTRY.get(name)


def make_evidence(quote: str, relevance: str) -> Evidence:
    """Trim a quote to the schema cap; fall back if empty."""
    quote = quote.strip()[:550] or "Resume content."
    return Evidence(quote=quote, relevance=relevance.strip()[:380] or "Relevant.")
