"""LangChain models wrapped with usage metering."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from multiagent_os.llm.catalog import ModelCatalog, get_model_catalog
from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.keys import KeySource
from multiagent_os.llm.usage import record_usage_event, settle_platform_credits


def _usage_from_message(message: AIMessage) -> tuple[int, int]:
    meta = message.response_metadata or {}
    usage = meta.get("token_usage") or meta.get("usage") or {}
    input_tokens = int(usage.get("input_tokens", usage.get("prompt_tokens", 0)))
    output_tokens = int(usage.get("output_tokens", usage.get("completion_tokens", 0)))
    if input_tokens == 0 and output_tokens == 0:
        output_tokens = max(1, len(str(message.content)) // 4)
        input_tokens = 1
    return input_tokens, output_tokens


class MeteredChatModel(BaseChatModel):
    inner: BaseChatModel
    ctx: LlmCallContext
    provider: str
    model_id: str
    key_source: KeySource
    reserved_usd: Decimal = Field(default=Decimal("0"))

    @property
    def _llm_type(self) -> str:
        return f"metered-{self.inner._llm_type}"

    async def _record(self, *, input_tokens: int, output_tokens: int, latency_ms: int) -> None:
        catalog: ModelCatalog = get_model_catalog()
        cost = catalog.estimate_chat_cost_usd(
            provider=self.provider,
            model_id=self.model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        await record_usage_event(
            self.ctx.session,
            workspace_id=self.ctx.workspace_id,
            user_id=self.ctx.user_id,
            run_id=self.ctx.run_id,
            node=self.ctx.node,
            model=self.model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            cost_usd=cost,
            key_source=self.key_source,
        )
        from multiagent_os.observability.llm import record_metered_llm_call

        record_metered_llm_call(
            model=self.model_id,
            provider=self.provider,
            key_source=str(self.key_source),
            node=self.ctx.node,
            task=str(self.ctx.task) if self.ctx.task else None,
            prompt_name=None,
            prompt_version=None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            cost_usd=float(cost),
        )
        if self.key_source == "platform" and self.reserved_usd > Decimal("0"):
            await settle_platform_credits(
                self.ctx.session,
                workspace_id=self.ctx.workspace_id,
                reserved_usd=self.reserved_usd,
                actual_usd=cost,
            )

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self.inner._generate(messages, stop=stop, run_manager=run_manager, **kwargs)

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        start = time.perf_counter()
        result = await self.inner._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)
        latency_ms = int((time.perf_counter() - start) * 1000)
        message = result.generations[0].message
        if isinstance(message, AIMessage):
            input_tokens, output_tokens = _usage_from_message(message)
            await self._record(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
            )
        return result

    def with_structured_output(
        self,
        schema: type[BaseModel] | dict[str, Any],
        **kwargs: Any,
    ) -> Runnable[Any, Any]:
        return self.inner.with_structured_output(schema, **kwargs)


class MeteredEmbeddings(Embeddings):
    def __init__(
        self,
        *,
        inner: Embeddings,
        ctx: LlmCallContext,
        provider: str,
        model_id: str,
        key_source: KeySource,
        dimensions: int,
    ) -> None:
        self.inner = inner
        self.ctx = ctx
        self.provider = provider
        self.model_id = model_id
        self.key_source = key_source
        self.dimensions = dimensions

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        start = time.perf_counter()
        vectors = self.inner.embed_documents(texts)
        latency_ms = int((time.perf_counter() - start) * 1000)
        self._validate_dims(vectors)
        self._sync_record(input_tokens=sum(len(t) for t in texts) // 4, latency_ms=latency_ms)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        start = time.perf_counter()
        vector = self.inner.embed_query(text)
        latency_ms = int((time.perf_counter() - start) * 1000)
        self._validate_dims([vector])
        self._sync_record(input_tokens=len(text) // 4, latency_ms=latency_ms)
        return vector

    def _validate_dims(self, vectors: list[list[float]]) -> None:
        for vector in vectors:
            if len(vector) != self.dimensions:
                msg = f"Embedding dimension {len(vector)} != configured {self.dimensions}"
                raise ValueError(msg)

    def _sync_record(self, *, input_tokens: int, latency_ms: int) -> None:
        # Embedding hooks are sync, but usage rows live on an async session.
        # Recording here raced the caller's transaction and stalled the worker.
        _ = input_tokens, latency_ms
