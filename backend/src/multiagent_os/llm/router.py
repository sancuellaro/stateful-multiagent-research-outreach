"""Provider-agnostic LangChain model router."""

from __future__ import annotations

from decimal import Decimal
from typing import cast

from fastapi import HTTPException, status
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel

from multiagent_os.core.config import Settings, get_settings
from multiagent_os.llm.catalog import ProviderName, TaskKind, get_model_catalog
from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.keys import ResolvedKey, resolve_provider_key
from multiagent_os.llm.metering import MeteredChatModel, MeteredEmbeddings
from multiagent_os.llm.providers.mock import MockChatModel, MockEmbeddings
from multiagent_os.llm.usage import QuotaExceededError, lock_workspace, reserve_platform_credits

_RESERVE_INPUT_TOKENS = 2048
_RESERVE_OUTPUT_TOKENS = 1024


def _active_provider(settings: Settings) -> ProviderName:
    name = settings.llm_provider.strip().lower()
    if name not in {"openai", "anthropic", "google", "openrouter", "mock"}:
        msg = f"Unsupported LLM_PROVIDER: {settings.llm_provider}"
        raise ValueError(msg)
    return cast(ProviderName, name)


def _build_chat_model(
    *, provider: ProviderName, model_id: str, api_key: str | None
) -> BaseChatModel:
    if provider == "mock":
        return MockChatModel(model_id=model_id)
    if api_key is None:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="API key required")
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model_id, api_key=api_key)
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model_id, api_key=api_key)
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=model_id, google_api_key=api_key)
    if provider == "openrouter":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model_id,
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
        )
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown provider")


def _build_embeddings(
    *,
    provider: ProviderName,
    model_id: str,
    api_key: str | None,
    dimensions: int,
) -> Embeddings:
    if provider == "mock":
        return MockEmbeddings(model_id=model_id, dimensions=dimensions)
    if api_key is None:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="API key required")
    if provider == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(model=model_id, openai_api_key=api_key, dimensions=dimensions)
    if provider == "openrouter":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model=model_id,
            openai_api_key=api_key,
            dimensions=dimensions,
            openai_api_base="https://openrouter.ai/api/v1",
        )
    if provider == "google":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return GoogleGenerativeAIEmbeddings(model=model_id, google_api_key=api_key)
    # Anthropic catalog uses mock embeddings id in yaml
    return MockEmbeddings(model_id=model_id, dimensions=dimensions)


async def get_chat_model(ctx: LlmCallContext, task: TaskKind) -> BaseChatModel:
    settings = get_settings()
    provider = _active_provider(settings)
    catalog = get_model_catalog()
    model_id = catalog.chat_model_id(provider, task)

    if provider == "mock":
        resolved = ResolvedKey(api_key=None, key_source="mock", provider="mock")
        reserved = Decimal("0")
    else:
        await lock_workspace(ctx.session, ctx.workspace_id)
        resolved = await resolve_provider_key(
            ctx.session,
            workspace_id=ctx.workspace_id,
            provider=provider,
        )
        reserved = Decimal("0")
        if resolved.key_source == "platform":
            reserved = catalog.estimate_chat_cost_usd(
                provider=provider,
                model_id=model_id,
                input_tokens=_RESERVE_INPUT_TOKENS,
                output_tokens=_RESERVE_OUTPUT_TOKENS,
            )
            try:
                await reserve_platform_credits(
                    ctx.session,
                    workspace_id=ctx.workspace_id,
                    amount_usd=reserved,
                )
            except QuotaExceededError as exc:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail="Managed credit quota exceeded",
                ) from exc

    inner = _build_chat_model(provider=provider, model_id=model_id, api_key=resolved.api_key)
    return MeteredChatModel(
        inner=inner,
        ctx=ctx,
        provider=provider,
        model_id=model_id,
        key_source=resolved.key_source,
        reserved_usd=reserved,
    )


async def get_embeddings(ctx: LlmCallContext) -> tuple[Embeddings, str]:
    settings = get_settings()
    provider = _active_provider(settings)
    catalog = get_model_catalog()
    model_id = catalog.embedding_model_id(provider)
    dimensions = settings.embedding_dim

    if provider == "mock":
        resolved = ResolvedKey(api_key=None, key_source="mock", provider="mock")
    else:
        await lock_workspace(ctx.session, ctx.workspace_id)
        resolved = await resolve_provider_key(
            ctx.session,
            workspace_id=ctx.workspace_id,
            provider=provider,
        )

    inner = _build_embeddings(
        provider=provider,
        model_id=model_id,
        api_key=resolved.api_key,
        dimensions=dimensions,
    )
    wrapped = MeteredEmbeddings(
        inner=inner,
        ctx=ctx,
        provider=provider,
        model_id=model_id,
        key_source=resolved.key_source,
        dimensions=dimensions,
    )
    return wrapped, model_id
