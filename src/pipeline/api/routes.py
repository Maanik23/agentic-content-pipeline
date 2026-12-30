"""API endpoints: sync generation and SSE streaming."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, Request
from redis.exceptions import RedisError
from sse_starlette.sse import EventSourceResponse

from pipeline import __version__
from pipeline.api.schemas import HealthResponse, PipelineRequest, PipelineResponse
from pipeline.cache.semantic import SemanticCache
from pipeline.config import Settings
from pipeline.graph.workflow import create_pipeline

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(version=__version__)


@router.post("/generate", response_model=PipelineResponse)
async def generate(req: PipelineRequest, request: Request) -> PipelineResponse:
    """Run the full pipeline and return the final result."""
    cache: SemanticCache | None = request.app.state.cache
    if cache:
        try:
            hit = await cache.get(req.topic, scope=req.brand_context)
        except RedisError:
            logger.warning("Semantic cache unavailable, generating without it", exc_info=True)
            cache = hit = None
        if hit:
            return PipelineResponse.model_validate_json(hit)

    settings: Settings = request.app.state.settings
    pipeline = create_pipeline(settings)

    result = await pipeline.ainvoke({
        "topic": req.topic,
        "brand_context": req.brand_context,
        "revision_count": 0,
        "trace": [],
    })

    response = PipelineResponse(
        final_content=result.get("final_content", result.get("draft", "")),
        strategy=result["strategy"],
        review=result.get("review"),
        revision_count=result.get("revision_count", 0),
        trace=result.get("trace", []),
    )
    if cache and response.review and response.review.approved:
        try:
            await cache.set(req.topic, response.model_dump_json(), scope=req.brand_context)
        except RedisError:
            logger.warning("Semantic cache unavailable, result not stored", exc_info=True)
    return response


@router.post("/generate/stream")
async def generate_stream(req: PipelineRequest, request: Request) -> EventSourceResponse:
    """Stream pipeline progress as Server-Sent Events.

    Each event corresponds to one agent completing its work.
    """
    settings: Settings = request.app.state.settings
    pipeline = create_pipeline(settings)

    async def event_stream() -> AsyncGenerator[dict[str, Any]]:
        async for chunk in pipeline.astream(
            {
                "topic": req.topic,
                "brand_context": req.brand_context,
                "revision_count": 0,
                "trace": [],
            },
            stream_mode="updates",
        ):
            for node_name, update in chunk.items():
                yield {
                    "event": node_name,
                    "data": json.dumps(update, default=str),
                }

    return EventSourceResponse(event_stream())
