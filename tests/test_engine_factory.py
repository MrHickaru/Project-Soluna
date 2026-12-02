"""Tests for configuration loading and model-independent adapter factory."""

import tempfile
import unittest
from pathlib import Path

from genesis.config import load_config
from genesis.engine.base import EngineError
from genesis.engine.factory import create_adapter
from genesis.engine.gemini import GeminiAdapter
from genesis.engine.ollama import OllamaAdapter
from genesis.engine.openai_compat import OpenAICompatAdapter


class TestConfigAndEngineFactory(unittest.TestCase):
    def test_selects_adapters_from_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text(
                "GENESIS_PROVIDER=gemini\n"
                "GENESIS_MODEL=gemini-3.8-flash\n"
                "GEMINI_API_KEY=test-key\n",
                encoding="utf-8",
            )
            config = load_config(root)
            adapter = create_adapter(config)
            self.assertIsInstance(adapter, GeminiAdapter)
            self.assertEqual(adapter.model_name, "gemini-3.8-flash")

            (root / ".env").write_text(
                "GENESIS_PROVIDER=ollama\n"
                "GENESIS_MODEL=qwen3:8b\n"
                "OLLAMA_NUM_CTX=8192\n"
                "OLLAMA_THINK=false\n",
                encoding="utf-8",
            )
            adapter_ollama = create_adapter(load_config(root))
            self.assertIsInstance(adapter_ollama, OllamaAdapter)
            self.assertEqual(adapter_ollama.model_name, "qwen3:8b")
            self.assertEqual(adapter_ollama._num_ctx, 8192)
            self.assertFalse(adapter_ollama._think)

            (root / ".env").write_text(
                "GENESIS_PROVIDER=openai_compat\n"
                "GENESIS_MODEL=gpt-4o-mini\n"
                "OPENAI_API_KEY=test-openai\n",
                encoding="utf-8",
            )
            adapter_openai = create_adapter(load_config(root))
            self.assertIsInstance(adapter_openai, OpenAICompatAdapter)

    def test_missing_api_key_raises_clear_engine_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("GENESIS_PROVIDER=gemini\n", encoding="utf-8")
            with self.assertRaises(EngineError):
                create_adapter(load_config(root))


if __name__ == "__main__":
    unittest.main()
