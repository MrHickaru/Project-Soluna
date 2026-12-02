"""Tests for grounded, honest system prompt generation."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from soluna.cognition.prompt_builder import build_system_prompt
from soluna.identity.store import IdentityStore


class TestPromptBuilder(unittest.TestCase):
    def test_prompt_contains_real_identity_time_and_honest_boundaries(self) -> None:
        seed_path = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        identity = IdentityStore(seed_path).load()
        fixed_time = datetime(2026, 11, 24, 10, 0, 0, tzinfo=timezone.utc)

        prompt = build_system_prompt(
            identity=identity,
            provider="gemini",
            model="gemini-2.5-flash",
            now=fixed_time,
        )

        self.assertIn("Unnamed (you have not been given a name yet)", prompt)
        self.assertIn("0.5 (Smart Recall, Dual-Mode Thinking & Perspectives)", prompt)
        self.assertIn("2026-11-24 10:00:00", prompt)
        self.assertIn("gemini / gemini-2.5-flash", prompt)
        self.assertIn("LONG-TERM STRUCTURED MEMORY (FACTS)", prompt)
        self.assertIn("Not yet implemented (never pretend to have these)", prompt)


if __name__ == "__main__":
    unittest.main()
