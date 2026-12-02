"""Configuration loading for Project Soluna."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SolunaConfig:
    """Resolved runtime configuration for Project Soluna."""

    project_root: Path
    data_dir: Path
    identity_path: Path
    memory_db_path: Path
    backups_dir: Path
    provider: str
    model: str
    gemini_api_key: str | None
    openai_api_key: str | None
    openai_base_url: str
    ollama_base_url: str
    personality_path: Path | None = None
    thinker_model: str | None = None
    subconscious_model: str | None = None
    comfyui_base_url: str = "http://localhost:8188"
    comfyui_checkpoint: str | None = None
    ollama_num_ctx: int = 8192
    ollama_think: bool | None = None
    temperature: float = 0.7
    timeout_seconds: int = 120


def parse_env_file(env_path: Path) -> dict[str, str]:
    """Parse a simple .env file into key-value pairs without external dependencies."""
    values: dict[str, str] = {}
    if not env_path.exists():
        return values

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def load_config(project_root: Path | None = None) -> SolunaConfig:
    """Load configuration from environment variables and optional .env file."""
    root = project_root or Path(__file__).resolve().parent.parent
    env_values = parse_env_file(root / ".env")

    def get(key: str, default: str | None = None) -> str | None:
        # Explicit process env overrides .env so tests and CLI overrides work cleanly.
        return os.environ.get(key) or env_values.get(key) or default

    data_dir = root / "data"
    provider = (get("SOLUNA_PROVIDER", "gemini") or "gemini").strip().lower()
    default_models = {
        "gemini": "gemini-3.8-flash",
        "openai_compat": "gpt-4o-mini",
        "ollama": "qwen3:8b",
    }
    model = (get("SOLUNA_MODEL") or default_models.get(provider, "gemini-3.8-flash")).strip()
    thinker_model = (get("SOLUNA_THINKER_MODEL") or "").strip() or None
    subconscious_model = (get("SOLUNA_SUBCONSCIOUS_MODEL") or "").strip() or None

    raw_num_ctx = get("OLLAMA_NUM_CTX", "8192") or "8192"
    try:
        ollama_num_ctx = max(1024, int(raw_num_ctx))
    except ValueError:
        ollama_num_ctx = 8192

    raw_think = get("OLLAMA_THINK")
    ollama_think: bool | None = None
    if raw_think is not None:
        normalized = raw_think.strip().lower()
        if normalized in ("true", "1", "yes"):
            ollama_think = True
        elif normalized in ("false", "0", "no"):
            ollama_think = False

    return SolunaConfig(
        project_root=root,
        data_dir=data_dir,
        identity_path=data_dir / "identity.json",
        personality_path=data_dir / "personality.json",
        memory_db_path=data_dir / "memory.db",
        backups_dir=root / "backups",
        provider=provider,
        model=model,
        thinker_model=thinker_model,
        subconscious_model=subconscious_model,
        gemini_api_key=get("GEMINI_API_KEY"),
        openai_api_key=get("OPENAI_API_KEY"),
        openai_base_url=(get("OPENAI_BASE_URL", "https://api.openai.com/v1") or "").rstrip("/"),
        ollama_base_url=(get("OLLAMA_BASE_URL", "http://localhost:11434") or "").rstrip("/"),
        comfyui_base_url=(get("COMFYUI_BASE_URL", "http://localhost:8188") or "").rstrip("/"),
        comfyui_checkpoint=(get("COMFYUI_CHECKPOINT") or "").strip() or None,
        ollama_num_ctx=ollama_num_ctx,
        ollama_think=ollama_think,
    )
