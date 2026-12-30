"""Pipeline configuration via environment variables."""

from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "PIPELINE_", "env_file": ".env"}

    # LLM: provider and model are swappable without code changes
    llm_provider: str = "openai"
    llm_model: str = "gpt-6-luna"
    llm_temperature: float | None = None  # None keeps the default of the model
    llm_api_key: str = ""

    # Semantic cache of the API, needs Redis and OpenAI embeddings
    enable_cache: bool = False
    embedding_model: str = "text-embedding-3-small"
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl: int = 3600
    cache_similarity_threshold: float = 0.92

    # API server
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Pipeline behaviour
    max_revisions: int = 3
    review_score_threshold: float = 7.0
    enable_hitl: bool = False
