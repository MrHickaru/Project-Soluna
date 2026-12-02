"""Factory for creating a ModelAdapter from GenesisConfig."""

from __future__ import annotations

from genesis.config import GenesisConfig
from genesis.engine.base import EngineError, ModelAdapter
from genesis.engine.gemini import GeminiAdapter
from genesis.engine.ollama import OllamaAdapter
from genesis.engine.openai_compat import OpenAICompatAdapter


def create_adapter(config: GenesisConfig) -> ModelAdapter:
    """Instantiate the configured language engine adapter."""
    if config.provider == "gemini":
        return GeminiAdapter(
            api_key=config.gemini_api_key or "",
            model_name=config.model,
            timeout_seconds=config.timeout_seconds,
        )
    if config.provider == "openai_compat":
        return OpenAICompatAdapter(
            api_key=config.openai_api_key or "",
            model_name=config.model,
            base_url=config.openai_base_url,
            timeout_seconds=config.timeout_seconds,
        )
    if config.provider == "ollama":
        return OllamaAdapter(
            model_name=config.model,
            base_url=config.ollama_base_url,
            num_ctx=config.ollama_num_ctx,
            think=config.ollama_think,
            timeout_seconds=config.timeout_seconds,
        )
    raise EngineError(
        f"Unknown GENESIS_PROVIDER '{config.provider}'. "
        "Supported providers: gemini, openai_compat, ollama."
    )
