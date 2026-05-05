"""Webhook event emitter.

INTENTIONAL STUB: persists every event to the local DB and (if WEBHOOK_URL is set)
fires a fire-and-forget POST. No HMAC signing, no retry queue, no DLQ — those
are roadmap items. The persisted log is the source of truth; redelivery would
be a follow-up scan over the events table.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx

from ai_recruiter.config import get_settings
from ai_recruiter.storage import EventRepository, session_scope

logger = logging.getLogger(__name__)


async def emit_event(*, org_id: str, type_: str, data: dict[str, Any]) -> None:
    event_id = f"evt-{uuid.uuid4().hex[:12]}"
    async with session_scope() as session:
        await EventRepository(session).record(
            org_id=org_id, event_id=event_id, type_=type_, data=data
        )

    settings = get_settings()
    if not settings.webhook_url:
        return

    payload = {"event_id": event_id, "type": type_, "org_id": org_id, "data": data}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(settings.webhook_url, json=payload)
    except Exception as e:  # pragma: no cover — best-effort
        logger.warning("webhook delivery failed: %s", e)
