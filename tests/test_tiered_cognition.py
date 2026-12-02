"""Tests for 3-tier cognitive routing (Voice -> Thinker -> Subconscious)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Sequence

from soluna.cognition.core import CognitionCore
from soluna.engine.base import ChatMessage, EngineResponse, ModelAdapter
from soluna.identity.store import IdentityStore
from soluna.memory.episodic import EpisodicMemoryStore
from soluna.personality.store import PersonalityStore


class MockTierAdapter(ModelAdapter):
    """Simple mock adapter that records calls and returns scripted replies."""

    def __init__(self, model_name: str, reply: str) -> None:
        self._model_name = model_name
        self._reply = reply
        self.calls: list[tuple[str, list[ChatMessage]]] = []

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
        self.calls.append((system_prompt, list(messages)))
        return EngineResponse(text=self._reply, model=self._model_name, provider="mock")


class TestTieredCognition(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        seed_identity = Path(__file__).resolve().parent.parent / "data" / "identity.example.json"
        shutil.copy(seed_identity, root / "identity.json")
        self.identity_store = IdentityStore(root / "identity.json")
        self.personality_store = PersonalityStore(root / "personality.json")
        self.memory_store = EpisodicMemoryStore(root / "memory.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_normal_turn_stays_on_voice(self) -> None:
        voice = MockTierAdapter("qwen3:8b", "Hey! Doing great.")
        thinker = MockTierAdapter("qwen3:14b", "Deep answer.")
        subconscious = MockTierAdapter("qwen3:30b-a3b", "{}")

        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=voice,
            thinker_adapter=thinker,
            subconscious_adapter=subconscious,
            personality_store=self.personality_store,
        )
        res = core.respond("Hi there")
        self.assertEqual(res.model, "qwen3:8b")
        self.assertEqual(res.text, "Hey! Doing great.")
        self.assertEqual(len(voice.calls), 1)
        self.assertEqual(len(thinker.calls), 0)

    def test_voice_escalates_to_thinker_and_queues_subconscious(self) -> None:
        voice = MockTierAdapter("qwen3:8b", "[ESCALATE: complex architectural question]")
        thinker = MockTierAdapter(
            "qwen3:14b",
            "Here is a thorough architectural breakdown.\n[SUBCONSCIOUS: note creator's interest in cognitive tiers]",
        )
        reflection_payload = json.dumps(
            {
                "summary": "Creator and Soluna discussed cognitive architecture.",
                "facts": [{"category": "shared_topic", "content": "Building a 3-tier cognitive architecture"}],
                "interests": ["cognitive architecture"],
                "preferences": [],
            }
        )
        subconscious = MockTierAdapter("qwen3:30b-a3b", reflection_payload)

        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=voice,
            thinker_adapter=thinker,
            subconscious_adapter=subconscious,
            personality_store=self.personality_store,
        )
        res = core.respond("Design my 3-tier cognitive brain")
        self.assertEqual(res.model, "qwen3:14b")
        self.assertEqual(res.text, "Here is a thorough architectural breakdown.")
        self.assertNotIn("SUBCONSCIOUS", res.text)
        self.assertEqual(core.subconscious_queue, ["note creator's interest in cognitive tiers"])

        reflection = core.reflect_on_session()
        self.assertEqual(len(subconscious.calls), 1)
        self.assertIn("note creator's interest in cognitive tiers", subconscious.calls[0][1][0].content)
        self.assertEqual(reflection.facts_added, 1)
        self.assertEqual(core.subconscious_queue, [])


if __name__ == "__main__":
    unittest.main()
