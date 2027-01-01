"""Attach catalog-derived cost and latency to Langfuse observations."""

from __future__ import annotations

from multiagent_os.observability.client import ensure_langfuse_client


def record_metered_llm_call(
    *,
    model: str,
    provider: str,
    key_source: str,
    node: str | None,
    task: str | None,
    prompt_name: str | None,
    prompt_version: str | None,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    cost_usd: float,
) -> None:
    client = ensure_langfuse_client()
    if client is None:
        return
    meta = {
        "model": model,
        "provider": provider,
        "key_source": key_source,
        "agent_node": node or "",
        "task": task or "",
        "prompt_name": prompt_name or "",
        "prompt_version": prompt_version or "",
        "input_tokens": str(input_tokens),
        "output_tokens": str(output_tokens),
        "latency_ms": str(latency_ms),
        "cost_usd": f"{cost_usd:.6f}",
        "trajectory_kind": "llm_usage",
    }
    try:
        client.create_event(name="llm:metered", metadata=meta)
    except (OSError, RuntimeError, TypeError, ValueError):
        return
