"""Integration tests for CognitionCore using a mock ModelAdapter."""

import tempfile
import unittest
from pathlib import Path

from genesis.cognition.core import CognitionCore
from genesis.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from genesis.identity.store import IdentityStore
from genesis.memory.episodic import EpisodicMemoryStore


class FakeModelAdapter(ModelAdapter):
    provider_name = "fake"
    model_name = "fake-model-1"

    def __init__(self, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.calls: list[tuple[str, list[ChatMessage]]] = []

    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        if self.should_fail:
            raise EngineError("Simulated failure")
        self.calls.append((system_prompt, list(messages)))
        last_user = messages[-1].content
        return EngineResponse(
            text=f"Acknowledged: {last_user}",
            provider=self.provider_name,
            model=self.model_name,
        )


class TestCognitionCore(unittest.TestCase):
    def test_turn_lifecycle_and_working_memory(self) -> None:
        seed_path = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "memory.db"
            adapter = FakeModelAdapter()
            core = CognitionCore(
                identity_store=IdentityStore(seed_path),
                memory_store=EpisodicMemoryStore(db_path),
                adapter=adapter,
            )

            r1 = core.respond("Hello, who are you?")
            self.assertEqual(r1.text, "Acknowledged: Hello, who are you?")

            r2 = core.respond("Do you remember what I just asked?")
            self.assertEqual(r2.text, "Acknowledged: Do you remember what I just asked?")

            # Second call should include prior user & assistant turns in working memory
            _, second_messages = adapter.calls[1]
            self.assertEqual(len(second_messages), 3)
            self.assertEqual(second_messages[0].content, "Hello, who are you?")
            self.assertEqual(second_messages[1].role, "assistant")
            self.assertEqual(second_messages[2].content, "Do you remember what I just asked?")

            turns = core.session_turns()
            self.assertEqual(len(turns), 4)
            core.close()

    def test_failed_engine_call_does_not_corrupt_session_turns(self) -> None:
        seed_path = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "memory.db"
            core = CognitionCore(
                identity_store=IdentityStore(seed_path),
                memory_store=EpisodicMemoryStore(db_path),
                adapter=FakeModelAdapter(should_fail=True),
            )

            with self.assertRaises(EngineError):
                core.respond("Hello?")

            self.assertEqual(len(core.session_turns()), 0)
            core.close()


if __name__ == "__main__":
    unittest.main()
