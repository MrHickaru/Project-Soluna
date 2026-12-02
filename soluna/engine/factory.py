"""Factory for creating a ModelAdapter from SolunaConfig."""

from __future__ import annotations

from soluna.config import SolunaConfig
from soluna.engine.base import EngineError, ModelAdapter
from soluna.engine.gemini import GeminiAdapter
from soluna.engine.ollama import OllamaAdapter
from soluna.engine.openai_compat import OpenAICompatAdapter


def create_adapter(config: SolunaConfig) -> ModelAdapter:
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
        f"Unknown SOLUNA_PROVIDER '{config.provider}'. "
        "Supported providers: gemini, openai_compat, ollama."
    )
