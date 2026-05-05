"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-05-05

Generates the same schema as `init_schema()` (SQLAlchemy `create_all` over
`Base.metadata`). For SQLite this migration just delegates; for Postgres it
gives you a real, version-controlled migration to roll forward.
"""
from __future__ import annotations

from alembic import op

from ai_recruiter.storage.orm import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
