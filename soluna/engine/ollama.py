"""Local Ollama REST API adapter for future offline/local migration."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

from soluna.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from soluna.engine.http import post_json


def _is_ollama_reachable(base_url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/tags", timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def ensure_ollama_running(base_url: str = "http://localhost:11434") -> bool:
    """Start local Ollama server automatically if it is not yet running."""
    if _is_ollama_reachable(base_url):
        return True

    if "localhost" not in base_url and "127.0.0.1" not in base_url:
        return False

    ollama_bin = shutil.which("ollama")
    if not ollama_bin:
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        if candidate.exists():
            ollama_bin = str(candidate)

    if not ollama_bin:
        return False

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        [ollama_bin, "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
    )

    for _ in range(15):
        time.sleep(0.5)
        if _is_ollama_reachable(base_url):
            return True
    return False


class OllamaAdapter(ModelAdapter):
    """Calls a local Ollama server's /api/chat endpoint."""

    provider_name = "ollama"

    def __init__(
        self,
        model_name: str = "qwen3:8b",
        base_url: str = "http://localhost:11434",
        num_ctx: int = 8192,
        think: bool | None = None,
        timeout_seconds: int = 120,
    ) -> None:
        self.model_name = model_name
        self._base_url = base_url.rstrip("/")
        self._num_ctx = num_ctx
        self._think = think
        self._timeout_seconds = timeout_seconds

    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        url = f"{self._base_url}/api/chat"
        api_messages = [{"role": "system", "content": system_prompt}]
        api_messages.extend({"role": m.role, "content": m.content} for m in messages)

        payload: dict[str, object] = {
            "model": self.model_name,
            "messages": api_messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self._num_ctx,
            },
        }
        if self._think is not None:
            payload["think"] = self._think

        data = post_json(
            url=url,
            payload=payload,
            timeout_seconds=self._timeout_seconds,
        )

        text = str(data.get("message", {}).get("content", "")).strip()
        if not text:
            raise EngineError(f"Ollama returned an empty response: {data}")

        return EngineResponse(text=text, provider=self.provider_name, model=self.model_name)

    def generate_stream(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> Iterator[str]:
        """Stream response tokens incrementally from Ollama's /api/chat endpoint."""
        url = f"{self._base_url}/api/chat"
        api_messages = [{"role": "system", "content": system_prompt}]
        api_messages.extend({"role": m.role, "content": m.content} for m in messages)

        payload: dict[str, object] = {
            "model": self.model_name,
            "messages": api_messages,
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_ctx": self._num_ctx,
            },
        }
        if self._think is not None:
            payload["think"] = self._think

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield str(token)
                    if chunk.get("done"):
                        break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise EngineError(f"Ollama streaming failed: {exc}") from exc

    def unload(self) -> None:
        """Ask Ollama to immediately evict this model from VRAM (keep_alive=0)."""
        try:
            post_json(
                url=f"{self._base_url}/api/generate",
                payload={"model": self.model_name, "keep_alive": 0},
                timeout_seconds=10,
            )
        except Exception:  # noqa: BLE001
            pass
