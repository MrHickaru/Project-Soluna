"""Google Gemini REST API adapter."""

from __future__ import annotations

from genesis.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from genesis.engine.http import post_json


class GeminiAdapter(ModelAdapter):
    """Calls Google Gemini's generateContent endpoint without external SDK lock-in."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model_name: str = "gemini-3.8-flash", timeout_seconds: int = 60) -> None:
        if not api_key:
            raise EngineError(
                "GEMINI_API_KEY is missing. Add it to your .env file to start the Gemini engine."
            )
        self._api_key = api_key
        self.model_name = model_name
        self._timeout_seconds = timeout_seconds

    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        contents = [
            {
                "role": "model" if msg.role == "assistant" else "user",
                "parts": [{"text": msg.content}],
            }
            for msg in messages
        ]
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        data = post_json(
            url=url,
            payload=payload,
            headers={"x-goog-api-key": self._api_key},
            timeout_seconds=self._timeout_seconds,
        )

        candidates = data.get("candidates") or []
        if not candidates:
            raise EngineError(f"Gemini returned no candidates: {data}")

        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(part.get("text", "")) for part in parts).strip()
        if not text:
            raise EngineError(f"Gemini returned an empty response: {data}")

        return EngineResponse(text=text, provider=self.provider_name, model=self.model_name)
