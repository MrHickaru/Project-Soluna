"""Tests for Phase 2 (Identity & Personality) and Phase 3 (Semantic Memory & Reflection)."""

import json
import tempfile
import unittest
from pathlib import Path

from genesis.cognition.core import CognitionCore
from genesis.engine.base import ChatMessage, EngineResponse, ModelAdapter
from genesis.identity.store import IdentityStore
from genesis.memory.episodic import EpisodicMemoryStore
from genesis.personality.store import PersonalityStore


class ReflectionStubAdapter(ModelAdapter):
    provider_name = "stub"
    model_name = "stub-0.4"

    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        if "Reflect on this conversation and return JSON" in messages[-1].content:
            payload = {
                "summary": "Creator and Genesis discussed astronomy and concise replies.",
                "facts": [
                    {"category": "creator", "content": "Creator enjoys astronomy."},
                    {"category": "preference", "content": "Creator prefers concise answers."},
                ],
                "interests": ["astronomy"],
                "preferences": ["keep replies concise"],
            }
            return EngineResponse(
                text=json.dumps(payload),
                provider=self.provider_name,
                model=self.model_name,
            )
        return EngineResponse(text="Understood.", provider=self.provider_name, model=self.model_name)


class TestPhase2And3(unittest.TestCase):
    def test_naming_personality_semantic_facts_and_reflection(self) -> None:
        seed_src = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            id_path = root / "identity.json"
            pers_path = root / "personality.json"
            db_path = root / "memory.db"
            id_path.write_text(seed_src.read_text(encoding="utf-8"), encoding="utf-8")

            core = CognitionCore(
                identity_store=IdentityStore(id_path),
                memory_store=EpisodicMemoryStore(db_path),
                adapter=ReflectionStubAdapter(),
                personality_store=PersonalityStore(pers_path),
            )

            # Naming
            core.set_name("Lyra")
            self.assertEqual(core.identity.display_name, "Lyra")
            self.assertEqual(IdentityStore(id_path).load().name, "Lyra")

            # Personality trait adjustment
            core.set_trait("curiosity", 0.85, reason="test adjustment")
            self.assertEqual(PersonalityStore(pers_path).load().traits["curiosity"], 0.85)
            self.assertEqual(len(PersonalityStore(pers_path).load().change_log), 1)

            # Conversation + reflection
            core.respond("I love astronomy, please keep replies concise.")
            result = core.reflect_and_close()
            self.assertIsNotNone(result.summary)
            self.assertEqual(result.facts_added, 2)
            self.assertEqual(result.interests_added, 1)
            self.assertEqual(result.preferences_added, 1)

            # Verify next session loads facts, interests, and preferences into prompt
            core2 = CognitionCore(
                identity_store=IdentityStore(id_path),
                memory_store=EpisodicMemoryStore(db_path),
                adapter=ReflectionStubAdapter(),
                personality_store=PersonalityStore(pers_path),
            )
            prompt = core2.current_system_prompt()
            self.assertIn("Name: Lyra", prompt)
            self.assertIn("Creator enjoys astronomy.", prompt)
            self.assertIn("astronomy", prompt)
            self.assertIn("keep replies concise", prompt)

            # Verify fact deletion
            facts = core2.list_facts()
            self.assertEqual(len(facts), 2)
            self.assertTrue(core2.delete_fact(facts[0].id))
            self.assertEqual(len(core2.list_facts()), 1)
            core2.close()


if __name__ == "__main__":
    unittest.main()
