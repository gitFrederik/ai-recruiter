"""Domain events emitted as side-effects from pipeline stages.

These are the integration surface for ATS / Slack / email integrations.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EventType(StrEnum):
    candidate_evaluated = "candidate.evaluated"
    decision_made = "decision.made"
    bias_flagged = "bias.flagged"
    evaluation_started = "evaluation.started"
    evaluation_completed = "evaluation.completed"


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    org_id: str
    type: EventType
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = Field(default_factory=dict)
