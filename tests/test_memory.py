"""Tests for SQLite episodic memory persistence."""

import tempfile
import unittest
from pathlib import Path

from genesis.memory.episodic import EpisodicMemoryStore


class TestEpisodicMemoryStore(unittest.TestCase):
    def test_session_and_turn_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "memory.db"
            store = EpisodicMemoryStore(db_path)

            session = store.start_session(stage="0.1", provider="gemini", model="gemini-2.5-flash")
            store.add_turn(session.session_id, "user", "Hello.")
            store.add_turn(session.session_id, "assistant", "Hello, Creator.", model_used="gemini/gemini-2.5-flash")
            store.add_turn(session.session_id, "user", "How are you?")
            store.end_session(session.session_id)

            turns = store.get_session_turns(session.session_id)
            self.assertEqual(len(turns), 3)
            self.assertEqual([t.role for t in turns], ["user", "assistant", "user"])
            self.assertEqual(turns[1].content, "Hello, Creator.")

            limited = store.get_session_turns(session.session_id, limit=2)
            self.assertEqual(len(limited), 2)
            self.assertEqual([t.content for t in limited], ["Hello, Creator.", "How are you?"])

            stats = store.get_stats()
            self.assertEqual(stats["sessions"], 1)
            self.assertEqual(stats["messages"], 3)


if __name__ == "__main__":
    unittest.main()
