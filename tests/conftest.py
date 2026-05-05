"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from ai_recruiter.config import reset_settings_cache
from ai_recruiter.storage import init_schema, reset_engine

SAMPLE_ROOT = Path(__file__).resolve().parents[1] / "data" / "sample"


@pytest.fixture(autouse=True)
def _stub_mode_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Force stub mode + per-test SQLite file. Prevents accidental real LLM calls."""
    db_path = tmp_path / "test.db"
    monkeypatch.setenv("LLM_MODE", "stub")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path}")
    monkeypatch.setenv("DEFAULT_ORG_ID", "test-org")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    reset_settings_cache()


@pytest.fixture
async def db() -> AsyncIterator[None]:
    """Reset SQLAlchemy engine + create schema once per test."""
    await reset_engine()
    await init_schema()
    yield
    await reset_engine()


@pytest.fixture
def sample_role_path() -> Path:
    return SAMPLE_ROOT / "roles" / "senior_backend.yaml"


@pytest.fixture
def sample_resumes_dir() -> Path:
    return SAMPLE_ROOT / "resumes"


def _which() -> str:  # tiny visible helper to assert env in tests
    return os.environ.get("LLM_MODE", "")
