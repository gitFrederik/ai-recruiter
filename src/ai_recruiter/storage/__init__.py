"""Storage: SQLAlchemy 2.x async, repository pattern, multi-tenant by `org_id`.

For the demo and tests we use `init_schema()` (SQLAlchemy `create_all`) since
SQLite is the default. Alembic skeleton lives under `migrations/` for Postgres
deploys; run via `make migrate`.
"""

from .db import get_engine, get_sessionmaker, init_schema, reset_engine, session_scope
from .repositories import (
    ApplicantRepository,
    CacheRepository,
    CallLogRepository,
    DecisionRepository,
    EvaluationRepository,
    EventRepository,
    FeedbackRepository,
    RoleRepository,
)

__all__ = [
    "ApplicantRepository",
    "CacheRepository",
    "CallLogRepository",
    "DecisionRepository",
    "EvaluationRepository",
    "EventRepository",
    "FeedbackRepository",
    "RoleRepository",
    "get_engine",
    "get_sessionmaker",
    "init_schema",
    "reset_engine",
    "session_scope",
]
