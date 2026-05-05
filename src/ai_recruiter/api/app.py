"""FastAPI app factory + lifecycle."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ai_recruiter import __version__
from ai_recruiter.config import get_settings
from ai_recruiter.storage import init_schema

from .routes_candidates import router as candidates_router
from .routes_evaluations import router as evaluations_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await init_schema()
    yield


app = FastAPI(
    title="ai-recruiter",
    version=__version__,
    description=(
        "AI recruiting agent. POST /evaluations to kick off a job; "
        "GET /evaluations/{id} to poll; GET /candidates/{id}/report for output."
    ),
    lifespan=lifespan,
)
app.include_router(evaluations_router)
app.include_router(candidates_router)


@app.get("/health")
async def health() -> dict[str, object]:
    s = get_settings()
    return {
        "status": "ok",
        "llm_mode": s.llm_mode,
        "llm_ready": s.llm_ready(),
        "default_org": s.default_org_id,
    }
