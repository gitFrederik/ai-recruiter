"""Pluggable scorer registry.

By default, the LLM rubric pass scores every criterion. Registering a
`BaseScorer` here overrides the LLM's score for that one criterion with a
deterministic computation. Out of the box, only `skill_match` is registered —
hiring managers love a hard, audit-friendly skill-overlap signal.
"""

from .base import SCORER_REGISTRY, BaseScorer, get_scorer, register_scorer
from .experience_depth import ExperienceDepthScorer
from .skill_match import SkillMatchScorer

# Default registrations.
register_scorer(SkillMatchScorer())

__all__ = [
    "SCORER_REGISTRY",
    "BaseScorer",
    "ExperienceDepthScorer",
    "SkillMatchScorer",
    "get_scorer",
    "register_scorer",
]
