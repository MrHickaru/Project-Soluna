"""Tests for Milestone 0.5: FTS5 recall, perspectives, feedback, and zero-swap dual-mode thinking."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Sequence

from soluna.cognition.core import CognitionCore
from soluna.config import SolunaConfig
from soluna.engine.base import ChatMessage, EngineResponse, ModelAdapter
from soluna.engine.factory import create_tiered_adapters
from soluna.identity.store import IdentityStore
from soluna.memory.episodic import EpisodicMemoryStore
from soluna.personality.store import PersonalityStore


class RecordingAdapter(ModelAdapter):
    def __init__(self, reply: str, model_name: str = "qwen3:8b") -> None:
        self._reply = reply
        self._model_name = model_name
        self.last_system_prompt: str = ""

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
        return EngineResponse(text=self._reply, model=self._model_name, provider="mock")


class TestMilestone05(unittest.TestCase):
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

    def test_fts5_recalls_relevant_past_turns(self) -> None:
        # Session 1: talk about astronomy and telescopes
        s1 = self.memory_store.start_session("0.5", "mock", "qwen3:8b")
        self.memory_store.add_turn(s1.session_id, "user", "I love astrophotography and buying a refractor telescope.")
        self.memory_store.add_turn(s1.session_id, "assistant", "Refractor telescopes are great for deep-sky astrophotography.")
        self.memory_store.end_session(s1.session_id)

        # Session 2: ask about telescopes -> should auto-recall Session 1 turns into system prompt
        adapter = RecordingAdapter("Sure, let's talk telescopes!")
        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=adapter,
            personality_store=self.personality_store,
        )
        core.respond("Do you remember what telescope I liked?")
        self.assertIn("RELEVANT RECALLED EXCHANGES", adapter.last_system_prompt)
        self.assertIn("refractor telescope", adapter.last_system_prompt)

    def test_reflection_stores_perspectives_and_feedback(self) -> None:
        payload = json.dumps(
            {
                "summary": "Creator gave style feedback and discussed local AI.",
                "facts": [],
                "interests": ["local AI"],
                "preferences": [],
                "perspectives": [
                    {
                        "topic": "local-first AI",
                        "view": "Small local models with strong memory beat huge slow models for daily use.",
                        "confidence": 0.75,
                    }
                ],
                "feedback": [
                    {"category": "style", "note": "Keep answers concise and direct."}
                ],
            }
        )
        adapter = RecordingAdapter(payload)
        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=adapter,
            personality_store=self.personality_store,
        )
        core.respond("Keep answers concise and direct.")
        result = core.reflect_on_session()
        self.assertEqual(result.perspectives_updated, 1)
        self.assertEqual(result.feedback_added, 1)

        prompt = core.current_system_prompt()
        self.assertIn("PERSPECTIVES & FEEDBACK LEARNED", prompt)
        self.assertIn("local-first AI", prompt)
        self.assertIn("Keep answers concise and direct.", prompt)

    def test_zero_swap_dual_mode_for_ollama(self) -> None:
        cfg = SolunaConfig(
            project_root=self.root,
            data_dir=self.root,
            identity_path=self.root / "identity.json",
            memory_db_path=self.root / "memory.db",
            backups_dir=self.root / "backups",
            provider="ollama",
            model="qwen3:8b",
            gemini_api_key=None,
            openai_api_key=None,
            openai_base_url="",
            ollama_base_url="http://localhost:11434",
            ollama_think=False,
        )
        voice, thinker, subconscious = create_tiered_adapters(cfg)
        self.assertEqual(voice.model_name, "qwen3:8b")
        self.assertIsNotNone(thinker)
        self.assertEqual(thinker.model_name, "qwen3:8b")
        self.assertIs(subconscious, thinker)
        self.assertFalse(voice._think)  # type: ignore[attr-defined]
        self.assertTrue(thinker._think)  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
