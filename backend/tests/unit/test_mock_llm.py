"""Mock LLM determinism tests."""

from __future__ import annotations

import json

from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from multiagent_os.llm.providers.mock import MockChatModel, MockEmbeddings


def test_mock_chat_is_deterministic() -> None:
    model = MockChatModel(model_id="mock-extract-v1")
    messages = [HumanMessage(content="please extract fields")]
    first = model.invoke(messages).content
    second = model.invoke(messages).content
    assert first == second
    data = json.loads(str(first))
    assert data["candidates"][0]["title"] == "Software Engineer"


def test_mock_embeddings_dimension_and_stability() -> None:
    embed = MockEmbeddings(model_id="mock-embed-v1", dimensions=1536)
    a = embed.embed_query("hello")
    b = embed.embed_query("hello")
    c = embed.embed_query("world")
    assert len(a) == 1536
    assert a == b
    assert a != c


def test_mock_structured_output() -> None:
    class Verdict(BaseModel):
        verdict: str
        reason: str

    model = MockChatModel()
    structured = model.with_structured_output(Verdict)
    result = structured.invoke([HumanMessage(content="judge this")])
    assert result.verdict == "supported"
    assert result.reason
