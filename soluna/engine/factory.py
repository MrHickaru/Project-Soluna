"""Factory for creating a ModelAdapter from SolunaConfig."""

from __future__ import annotations

from soluna.config import SolunaConfig
from soluna.engine.base import EngineError, ModelAdapter
from soluna.engine.gemini import GeminiAdapter
from soluna.engine.ollama import OllamaAdapter
from soluna.engine.openai_compat import OpenAICompatAdapter


def create_adapter(
    config: SolunaConfig,
    model_override: str | None = None,
    think_override: bool | None = None,
) -> ModelAdapter:
    """Instantiate the configured language engine adapter."""
    target_model = (model_override or config.model).strip()
    if config.provider == "gemini":
        return GeminiAdapter(
            api_key=config.gemini_api_key or "",
            model_name=target_model,
            timeout_seconds=config.timeout_seconds,
        )
    if config.provider == "openai_compat":
        return OpenAICompatAdapter(
            api_key=config.openai_api_key or "",
            model_name=target_model,
            base_url=config.openai_base_url,
            timeout_seconds=config.timeout_seconds,
        )
    if config.provider == "ollama":
        think_flag = config.ollama_think if think_override is None else think_override
        return OllamaAdapter(
            model_name=target_model,
            base_url=config.ollama_base_url,
            num_ctx=config.ollama_num_ctx,
            think=think_flag,
            timeout_seconds=config.timeout_seconds,
        )
    raise EngineError(
        f"Unknown SOLUNA_PROVIDER '{config.provider}'. "
        "Supported providers: gemini, openai_compat, ollama."
    )


def create_tiered_adapters(
    config: SolunaConfig,
) -> tuple[ModelAdapter, ModelAdapter | None, ModelAdapter | None]:
    """Create (voice, thinker, subconscious) adapters from config.

    When running on Ollama without separate thinker/subconscious models configured,
    automatically enables zero-swap dual-mode thinking: the same model stays hot in
    VRAM with think=False for fast chat and think=True for deep reasoning/reflection.
    """
    voice = create_adapter(config)

    if config.thinker_model and config.thinker_model != config.model:
        thinker: ModelAdapter | None = create_adapter(config, model_override=config.thinker_model)
    elif config.provider == "ollama" and config.ollama_think is False:
        # Zero-swap dual-mode: same model in VRAM, deep reasoning enabled.
        thinker = create_adapter(config, think_override=True)
    else:
        thinker = None

    if config.subconscious_model and config.subconscious_model != config.model:
        subconscious: ModelAdapter | None = create_adapter(
            config, model_override=config.subconscious_model
        )
    else:
        subconscious = thinker

    return voice, thinker, subconscious
