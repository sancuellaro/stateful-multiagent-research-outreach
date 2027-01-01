"""Load model catalog from models.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from importlib import resources
from typing import Literal

import yaml

TaskKind = Literal["extract", "reason", "write", "judge"]
ProviderName = Literal["openai", "anthropic", "google", "openrouter", "mock"]


@dataclass(frozen=True)
class ModelPricing:
    input_per_1m_usd: Decimal
    output_per_1m_usd: Decimal


@dataclass(frozen=True)
class ProviderCatalog:
    tasks: dict[str, str]
    embedding: str
    models: dict[str, ModelPricing]


@dataclass(frozen=True)
class ModelCatalog:
    providers: dict[str, ProviderCatalog]

    def chat_model_id(self, provider: str, task: TaskKind) -> str:
        entry = self.providers[provider]
        return entry.tasks[task]

    def embedding_model_id(self, provider: str) -> str:
        return self.providers[provider].embedding

    def pricing(self, model_id: str, provider: str) -> ModelPricing:
        return self.providers[provider].models[model_id]

    def estimate_chat_cost_usd(
        self, *, provider: str, model_id: str, input_tokens: int, output_tokens: int
    ) -> Decimal:
        price = self.pricing(model_id, provider)
        return Decimal(input_tokens) * price.input_per_1m_usd / Decimal(1_000_000) + Decimal(
            output_tokens
        ) * price.output_per_1m_usd / Decimal(1_000_000)


def _parse_catalog(data: dict[str, object]) -> ModelCatalog:
    providers: dict[str, ProviderCatalog] = {}
    raw_providers = data.get("providers", {})
    if not isinstance(raw_providers, dict):
        msg = "models.yaml: providers must be a mapping"
        raise ValueError(msg)
    for provider_name, raw in raw_providers.items():
        if not isinstance(raw, dict):
            continue
        tasks_raw = raw.get("tasks", {})
        embedding = str(raw.get("embedding", ""))
        models_raw = raw.get("models", {})
        if not isinstance(tasks_raw, dict) or not isinstance(models_raw, dict):
            msg = f"models.yaml: invalid provider block for {provider_name}"
            raise ValueError(msg)
        tasks = {str(k): str(v) for k, v in tasks_raw.items()}
        models: dict[str, ModelPricing] = {}
        for model_id, price_row in models_raw.items():
            if not isinstance(price_row, dict):
                continue
            models[str(model_id)] = ModelPricing(
                input_per_1m_usd=Decimal(str(price_row.get("input_per_1m_usd", 0))),
                output_per_1m_usd=Decimal(str(price_row.get("output_per_1m_usd", 0))),
            )
        providers[str(provider_name)] = ProviderCatalog(
            tasks=tasks, embedding=embedding, models=models
        )
    return ModelCatalog(providers=providers)


@lru_cache(maxsize=1)
def get_model_catalog() -> ModelCatalog:
    pkg_path = resources.files("multiagent_os.config").joinpath("models.yaml")
    text = pkg_path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        msg = "models.yaml root must be a mapping"
        raise ValueError(msg)
    return _parse_catalog(data)
