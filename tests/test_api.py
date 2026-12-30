"""Runs the whole pipeline through the API with a fake model."""

import os
from collections.abc import Callable
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage

from pipeline.api.app import create_app
from pipeline.graph.state import ReviewResult, Strategy

REDIS_URL = os.getenv("PIPELINE_TEST_REDIS_URL", "")


class FakeLLM:
    """Writes numbered drafts. Odd drafts are rejected, even drafts are approved."""

    def __init__(self, strategy: Strategy) -> None:
        self.strategy = strategy
        self.drafts = 0

    def __call__(self, prompt: object) -> AIMessage:
        self.drafts += 1
        return AIMessage(f"draft {self.drafts}")

    def with_structured_output(self, schema: type) -> Callable[[object], Strategy | ReviewResult]:
        if schema is Strategy:
            return lambda prompt: self.strategy
        return lambda prompt: ReviewResult(
            approved=False, score=5 if self.drafts % 2 else 8, feedback="Add an example",
        )


class FakeEmbeddings(Embeddings):
    """Every topic about agents points in nearly the same direction."""

    def embed_query(self, text: str) -> list[float]:
        return [1.0, len(text) / 1000] if "agents" in text else [0.0, 1.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch, sample_strategy: Strategy) -> FakeLLM:
    fake = FakeLLM(sample_strategy)
    monkeypatch.setattr("pipeline.graph.workflow.get_llm", lambda settings: fake)
    monkeypatch.setattr("pipeline.api.app.get_embeddings", lambda settings: FakeEmbeddings())
    return fake


def generate(client: TestClient, topic: str, brand: str = "") -> dict:
    response = client.post("/generate", json={"topic": topic, "brand_context": brand})
    assert response.status_code == 200
    return response.json()


def test_rejected_draft_is_revised(llm: FakeLLM) -> None:
    with TestClient(create_app()) as client:
        result = generate(client, "AI agents")

    assert result["final_content"] == "draft 2"
    assert result["revision_count"] == 1
    assert result["review"]["approved"]


@pytest.mark.skipif(not REDIS_URL, reason="set PIPELINE_TEST_REDIS_URL to run it")
def test_similar_topic_is_answered_from_the_cache(
    llm: FakeLLM, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PIPELINE_ENABLE_CACHE", "true")
    monkeypatch.setenv("PIPELINE_REDIS_URL", REDIS_URL)
    brand = uuid4().hex

    with TestClient(create_app()) as client:
        first = generate(client, "AI agents in production", brand)
        assert generate(client, "Production AI agents", brand) == first
        assert llm.drafts == 2

        assert generate(client, "Cooking", brand)["final_content"] == "draft 4"
        assert generate(client, "AI agents in production", "other")["final_content"] == "draft 6"


def test_generates_when_redis_is_down(llm: FakeLLM, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PIPELINE_ENABLE_CACHE", "true")
    monkeypatch.setenv("PIPELINE_REDIS_URL", "redis://127.0.0.1:1/0")

    with TestClient(create_app()) as client:
        assert generate(client, "AI agents")["final_content"] == "draft 2"
