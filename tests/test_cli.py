"""Tests for CLI inspection and backup commands."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from genesis.cognition.core import CognitionCore
from genesis.config import GenesisConfig
from genesis.engine.base import ChatMessage, EngineResponse, ModelAdapter
from genesis.identity.store import IdentityStore
from genesis.interfaces.cli import handle_command
from genesis.memory.episodic import EpisodicMemoryStore


class StubAdapter(ModelAdapter):
    provider_name = "stub"
    model_name = "stub-1"

    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        return EngineResponse(text="Hello.", provider=self.provider_name, model=self.model_name)


class TestCLI(unittest.TestCase):
    def test_inspection_and_backup_commands(self) -> None:
        seed_src = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "data"
            data_dir.mkdir()
            (data_dir / "identity.json").write_text(seed_src.read_text(encoding="utf-8"), encoding="utf-8")

            config = GenesisConfig(
                project_root=root,
                data_dir=data_dir,
                identity_path=data_dir / "identity.json",
                memory_db_path=data_dir / "memory.db",
                backups_dir=root / "backups",
                provider="stub",
                model="stub-1",
                gemini_api_key=None,
                openai_api_key=None,
                openai_base_url="https://api.openai.com/v1",
                ollama_base_url="http://localhost:11434",
            )
            core = CognitionCore(
                identity_store=IdentityStore(config.identity_path),
                memory_store=EpisodicMemoryStore(config.memory_db_path),
                adapter=StubAdapter(),
            )
            core.respond("Hi")

            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertTrue(handle_command("/identity", core, config))
                self.assertTrue(handle_command("/memory", core, config))
                self.assertTrue(handle_command("/prompt", core, config))
                self.assertTrue(handle_command("/status", core, config))
                self.assertTrue(handle_command("/backup", core, config))
                self.assertFalse(handle_command("/exit", core, config))

            out = buf.getvalue()
            self.assertIn("genesis-001", out)
            self.assertIn("Hi", out)
            self.assertIn("Current System Prompt", out)
            self.assertIn("Backup created at:", out)
            backups = list((root / "backups").glob("genesis_backup_*"))
            self.assertEqual(len(backups), 1)
            self.assertTrue((backups[0] / "identity.json").exists())
            self.assertTrue((backups[0] / "memory.db").exists())
            core.close()


if __name__ == "__main__":
    unittest.main()
