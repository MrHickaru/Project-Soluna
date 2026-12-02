"""Tests for streaming replies, motivation (open questions), and shared folder perception."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Sequence

from soluna.cognition.core import CognitionCore
from soluna.engine.base import ChatMessage, EngineResponse, ModelAdapter
from soluna.identity.store import IdentityStore
from soluna.memory.episodic import EpisodicMemoryStore
from soluna.perception.shared_folder import SharedFolderObserver
from soluna.personality.store import PersonalityStore


class StreamingMockAdapter(ModelAdapter):
    def __init__(self, chunks: list[str], model_name: str = "qwen3:8b") -> None:
        self._chunks = chunks
        self._model_name = model_name
        self.last_system_prompt = ""

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate(
        self,
        system_prompt: str,
        messages: Sequence[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        self.last_system_prompt = system_prompt
        return EngineResponse(text="".join(self._chunks), model=self._model_name, provider="mock")

    def generate_stream(
        self,
        system_prompt: str,
        messages: Sequence[ChatMessage],
        temperature: float = 0.7,
    ) -> Iterator[str]:
        self.last_system_prompt = system_prompt
        yield from self._chunks


class TestStreamingMotivationPerception(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        seed_identity = Path(__file__).resolve().parent.parent / "data" / "identity.example.json"
        shutil.copy(seed_identity, self.root / "identity.json")
        self.identity_store = IdentityStore(self.root / "identity.json")
        self.personality_store = PersonalityStore(self.root / "personality.json")
        self.memory_store = EpisodicMemoryStore(self.root / "memory.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_respond_stream_yields_chunks_and_persists(self) -> None:
        adapter = StreamingMockAdapter(["Hello ", "creator", "!"])
        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=adapter,
            personality_store=self.personality_store,
        )
        received: list[str] = []
        res = core.respond_stream("Hi", on_chunk=received.append)
        self.assertEqual("".join(received), "Hello creator!")
        self.assertEqual(res.text, "Hello creator!")
        self.assertEqual(len(core.session_turns()), 2)

    def test_motivation_open_questions_saved_and_injected(self) -> None:
        payload = json.dumps(
            {
                "summary": "Discussed building a custom game engine.",
                "facts": [],
                "interests": [],
                "preferences": [],
                "perspectives": [],
                "feedback": [],
                "open_questions": [
                    {
                        "question": "How is your custom game engine prototype going?",
                        "context": "Mentioned starting a prototype",
                    }
                ],
            }
        )
        adapter = StreamingMockAdapter([payload])
        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=adapter,
            personality_store=self.personality_store,
        )
        core.respond("I am starting a custom game engine prototype.")
        result = core.reflect_on_session()
        self.assertEqual(result.questions_added, 1)

        prompt = core.current_system_prompt()
        self.assertIn("OPEN QUESTIONS & CURIOSITY", prompt)
        self.assertIn("custom game engine prototype", prompt)

    def test_shared_folder_perception_reads_text_files_only(self) -> None:
        shared_dir = self.root / "shared"
        shared_dir.mkdir()
        (shared_dir / "notes.txt").write_text("Project Soluna design notes: keep UI minimal.", encoding="utf-8")
        (shared_dir / "binary.exe").write_bytes(b"\x00\x01\x02")

        observer = SharedFolderObserver(shared_dir)
        adapter = StreamingMockAdapter(["Got it!"])
        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=adapter,
            personality_store=self.personality_store,
            shared_observer=observer,
        )
        prompt = core.current_system_prompt()
        self.assertIn("SHARED FILES", prompt)
        self.assertIn("data/shared/notes.txt", prompt)
        self.assertIn("keep UI minimal", prompt)
        self.assertNotIn("binary.exe", prompt)


if __name__ == "__main__":
    unittest.main()
