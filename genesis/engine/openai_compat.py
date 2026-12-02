"""OpenAI-compatible REST API adapter (OpenAI, OpenRouter, Groq, local vLLM)."""

from __future__ import annotations

from genesis.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from genesis.engine.http import post_json


class OpenAICompatAdapter(ModelAdapter):
    """Calls any /chat/completions compatible endpoint."""

    provider_name = "openai_compat"

    def __init__(
        self,
        api_key: str,
        model_name: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: int = 60,
    ) -> None:
        if not api_key:
            raise EngineError("OPENAI_API_KEY is missing for openai_compat provider.")
        self._api_key = api_key
        self.model_name = model_name
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        url = f"{self._base_url}/chat/completions"
        api_messages = [{"role": "system", "content": system_prompt}]
        api_messages.extend({"role": m.role, "content": m.content} for m in messages)

        data = post_json(
            url=url,
            payload={
                "model": self.model_name,
                "messages": api_messages,
                "temperature": temperature,
            },
            headers={"Authorization": f"Bearer {self._api_key}"},
            timeout_seconds=self._timeout_seconds,
        )

        choices = data.get("choices") or []
        if not choices:
            raise EngineError(f"Provider returned no choices: {data}")
        text = str(choices[0].get("message", {}).get("content", "")).strip()
        if not text:
            raise EngineError(f"Provider returned an empty message: {data}")

        return EngineResponse(text=text, provider=self.provider_name, model=self.model_name)
