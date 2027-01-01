"""Deterministic mock chat + embeddings for dev/CI."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, Field


def _fixture_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "tests" / "fixtures" / "llm"
        if candidate.is_dir():
            return candidate
    return Path("tests/fixtures/llm")


@lru_cache(maxsize=1)
def _chat_fixtures() -> dict[str, Any]:
    path = _fixture_root() / "chat_responses.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"default": "mock-response", "by_hint": {}}
    return data


def _hint_from_messages(messages: list[BaseMessage]) -> str:
    for message in reversed(messages):
        text = str(message.content).lower()
        for hint in ("extract", "reason", "write", "judge"):
            if hint in text:
                return hint
    return "default"


def mock_token_usage(messages: list[BaseMessage], content: str) -> tuple[int, int]:
    """Deterministic fake usage derived from the prompt and the reply."""
    input_tokens = max(1, sum(len(str(message.content)) for message in messages) // 4)
    output_tokens = max(1, len(content) // 4)
    return input_tokens, output_tokens


def _mock_chat_content(messages: list[BaseMessage]) -> str:
    fixtures = _chat_fixtures()
    hint = _hint_from_messages(messages)
    by_hint = fixtures.get("by_hint", {})
    if isinstance(by_hint, dict) and hint in by_hint:
        return str(by_hint[hint])
    return str(fixtures.get("default", "mock-response"))


def _deterministic_vector(text: str, *, dimensions: int) -> list[float]:
    seed = hashlib.sha256(text.encode("utf-8")).digest()
    values: list[float] = []
    counter = 0
    while len(values) < dimensions:
        block = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
        counter += 1
        for byte in block:
            values.append((byte / 127.5) - 1.0)
            if len(values) >= dimensions:
                break
    return values


class MockChatModel(BaseChatModel):
    model_id: str = Field(default="mock")

    @property
    def _llm_type(self) -> str:
        return "mock"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        content = _mock_chat_content(messages)
        input_tokens, output_tokens = mock_token_usage(messages, content)
        message = AIMessage(
            content=content,
            response_metadata={
                "token_usage": {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                }
            },
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def with_structured_output(
        self,
        schema: type[BaseModel] | dict[str, Any],
        **kwargs: Any,
    ) -> Runnable[Any, Any]:
        include_raw = bool(kwargs.get("include_raw"))

        def _structured(messages: list[BaseMessage]) -> BaseModel | dict[str, Any]:
            raw_text = _mock_chat_content(messages)
            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError:
                data = {"result": raw_text}
            if not (isinstance(schema, type) and issubclass(schema, BaseModel)):
                raise TypeError("schema must be a Pydantic model")
            parsed = schema.model_validate(data)
            if not include_raw:
                return parsed
            input_tokens, output_tokens = mock_token_usage(messages, raw_text)
            raw = AIMessage(
                content=raw_text,
                response_metadata={
                    "token_usage": {
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                    }
                },
            )
            return {"raw": raw, "parsed": parsed, "parsing_error": None}

        return RunnableLambda(_structured)


class MockEmbeddings(Embeddings):
    def __init__(self, *, model_id: str, dimensions: int) -> None:
        self.model_id = model_id
        self.dimensions = dimensions

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._one(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._one(text)

    def _one(self, text: str) -> list[float]:
        return _deterministic_vector(text, dimensions=self.dimensions)
