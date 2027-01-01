"""LLM provider adapters and guarded invocation (no secrets in state)."""

from multiagent_os.llm.router import get_chat_model, get_embeddings

__all__ = ["get_chat_model", "get_embeddings"]
