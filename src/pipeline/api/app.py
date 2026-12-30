"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from pipeline import __version__
from pipeline.api.routes import router
from pipeline.cache.semantic import SemanticCache
from pipeline.config import Settings
from pipeline.llm import get_embeddings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Initialize shared resources on startup, clean up on shutdown."""
    settings = Settings()
    app.state.settings = settings
    app.state.cache = (
        SemanticCache(
            settings.redis_url,
            get_embeddings(settings),
            threshold=settings.cache_similarity_threshold,
            ttl=settings.cache_ttl,
        )
        if settings.enable_cache
        else None
    )
    yield
    if app.state.cache:
        await app.state.cache.close()


def create_app() -> FastAPI:
    """Application factory, used by uvicorn and tests."""
    app = FastAPI(
        title="Agentic Content Pipeline",
        description="Multi-agent content generation with LangGraph",
        version=__version__,
        lifespan=lifespan,
    )
    app.include_router(router)
    return app
