"""Tests for Milestone 0.2: cross-session continuity, summaries, and elapsed time."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from genesis.cognition.core import CognitionCore
from genesis.cognition.prompt_builder import format_elapsed_time
from genesis.engine.base import ChatMessage, EngineResponse, ModelAdapter
from genesis.identity.store import IdentityStore
from genesis.memory.episodic import EpisodicMemoryStore


class EchoAdapter(ModelAdapter):
    provider_name = "fake"
    model_name = "fake-0.2"

    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        if "Reflect on this conversation and return JSON" in messages[-1].content:
            return EngineResponse(
                text='{"summary": "Creator and Genesis discussed starting Milestone 0.2.", "facts": [], "interests": [], "preferences": []}',
                provider=self.provider_name,
                model=self.model_name,
            )
        return EngineResponse(
            text=f"Reply to: {messages[-1].content}",
            provider=self.provider_name,
            model=self.model_name,
        )


class TestContinuityAcrossSessions(unittest.TestCase):
    def test_elapsed_time_formatting(self) -> None:
        now = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
        self.assertIn("No prior", format_elapsed_time(None, now))
        self.assertEqual(format_elapsed_time("2026-12-02T11:59:30+00:00", now), "Less than a minute ago.")
        self.assertEqual(format_elapsed_time("2026-12-02T11:45:00+00:00", now), "15 minutes ago.")
        self.assertEqual(format_elapsed_time("2026-12-02T09:30:00+00:00", now), "2 hours, 30 minutes ago.")
        self.assertEqual(format_elapsed_time("2026-11-30T10:00:00+00:00", now), "2 days, 2 hours ago.")

    def test_summary_persists_and_loads_in_next_session(self) -> None:
        seed_path = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "memory.db"
            store = EpisodicMemoryStore(db_path)
            adapter = EchoAdapter()

            # Session 1: converse and summarize on close
            core1 = CognitionCore(IdentityStore(seed_path), store, adapter)
            core1.respond("Let's start Milestone 0.2.")
            summary = core1.summarize_and_close()
            self.assertIsNotNone(summary)
            self.assertIn("Milestone 0.2", summary.summary)

            # Session 2: should automatically load Session 1's summary into its system prompt
            core2 = CognitionCore(IdentityStore(seed_path), store, adapter)
            self.assertEqual(len(core2.prior_summaries), 1)
            self.assertEqual(len(core2.unsummarized_prior_turns), 0)
            prompt = core2.current_system_prompt()
            self.assertIn("Creator and Genesis discussed starting Milestone 0.2.", prompt)
            core2.close()

    def test_unsummarized_prior_session_falls_back_to_recent_turns(self) -> None:
        seed_path = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "memory.db"
            store = EpisodicMemoryStore(db_path)
            adapter = EchoAdapter()

            # Session 1 closed without summary (like Stage 0.1 or abrupt exit)
            core1 = CognitionCore(IdentityStore(seed_path), store, adapter)
            core1.respond("Remember my favorite color is blue.")
            core1.close()

            # Session 2 should still recall the recent turns from Session 1
            core2 = CognitionCore(IdentityStore(seed_path), store, adapter)
            self.assertEqual(len(core2.prior_summaries), 0)
            self.assertEqual(len(core2.unsummarized_prior_turns), 2)
            prompt = core2.current_system_prompt()
            self.assertIn("Remember my favorite color is blue.", prompt)
            core2.close()


if __name__ == "__main__":
    unittest.main()
