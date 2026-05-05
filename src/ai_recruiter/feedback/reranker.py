"""Online re-ranker.

Adjusts criterion weights based on recruiter feedback for a given (org, role).
Simple: for each labeled candidate, fit ridge regression on rubric_features →
{good_fit: +1, bad_fit: -1}. Use the learned coefficients as multiplicative
weight nudges on the next evaluation's rubric.

INTENTIONAL SIMPLIFICATION: no train/eval split, no cross-validation, no
drift monitoring, no per-criterion confidence. Good enough for a vertical slice;
production would replace this with a proper ranking model trained per tenant.
"""

from __future__ import annotations

import logging

import numpy as np

from ai_recruiter.storage import FeedbackRepository, session_scope

logger = logging.getLogger(__name__)

# In-memory cache of label counts per (org, role). Persisted via FeedbackRepository.
_LABEL_COUNTS: dict[tuple[str, str], int] = {}


def record_label(
    org_id: str, role_id: str, applicant_id: str, label: str
) -> None:
    """Best-effort counter; the durable record is in feedback rows."""
    key = (org_id, role_id)
    _LABEL_COUNTS[key] = _LABEL_COUNTS.get(key, 0) + 1
    logger.info(
        "feedback recorded org=%s role=%s applicant=%s label=%s (n=%d)",
        org_id,
        role_id,
        applicant_id,
        label,
        _LABEL_COUNTS[key],
    )


async def learned_weight_nudges(
    org_id: str, role_id: str, *, ridge: float = 1.0
) -> dict[str, float]:
    """Return per-criterion weight multipliers learned from feedback.

    Cold-start safe: returns {} when there are <5 labels — pipelines apply no
    nudges in that regime.
    """
    async with session_scope() as session:
        rows = await FeedbackRepository(session).list_for_role(org_id, role_id)
    if len(rows) < 5:
        return {}

    criteria: list[str] = sorted({k for r in rows for k in r.rubric_features})
    if not criteria:
        return {}

    x = np.array(
        [[float(r.rubric_features.get(c, 0.0)) for c in criteria] for r in rows]
    )
    y = np.array([1.0 if r.label == "good_fit" else -1.0 for r in rows])

    # Ridge regression closed form: (X^T X + λI)^-1 X^T y
    xtx = x.T @ x
    reg = ridge * np.eye(len(criteria))
    try:
        coefs = np.linalg.solve(xtx + reg, x.T @ y)
    except np.linalg.LinAlgError:  # pragma: no cover
        return {}
    # Normalize to multipliers around 1.0; clamp to [0.5, 1.5].
    centered = coefs - coefs.mean()
    span = max(abs(centered.max()), abs(centered.min()), 1e-6)
    nudges = {c: float(np.clip(1.0 + centered[i] / span * 0.5, 0.5, 1.5))
              for i, c in enumerate(criteria)}
    return nudges
