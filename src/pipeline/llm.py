"""Model factory. Swap providers via config without touching agent code."""

from __future__ import annotations

from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from pydantic import SecretStr

from pipeline.config import Settings


def get_llm(settings: Settings) -> BaseChatModel:
    """Instantiate the configured chat model."""
    options: dict[str, Any] = {"model": settings.llm_model}
    if settings.llm_temperature is not None:
        options["temperature"] = settings.llm_temperature

    llm: BaseChatModel
    match settings.llm_provider:
        case "openai":
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(api_key=SecretStr(settings.llm_api_key), **options)
        case "google":
            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(google_api_key=settings.llm_api_key, **options)
        case "anthropic":
            from langchain_anthropic import ChatAnthropic

            llm = ChatAnthropic(api_key=SecretStr(settings.llm_api_key), **options)
        case provider:
            raise ValueError(
                f"Unsupported LLM provider: {provider}. "
                "Choose from: openai, google, anthropic"
            )
    return llm


def get_embeddings(settings: Settings) -> Embeddings:
    """Instantiate the embedding model of the semantic cache."""
    if settings.llm_provider != "openai":
        raise ValueError(
            "The semantic cache uses OpenAI embeddings: set PIPELINE_ENABLE_CACHE=false"
        )

    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=settings.embedding_model, api_key=SecretStr(settings.llm_api_key)
    )
