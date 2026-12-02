"""Tests for seed identity loading and validation."""

import json
import tempfile
import unittest
from pathlib import Path

from genesis.identity.store import IdentityStore


class TestIdentityStore(unittest.TestCase):
    def test_loads_real_seed_identity(self) -> None:
        seed_path = Path(__file__).resolve().parent.parent / "data" / "identity.json"
        identity = IdentityStore(seed_path).load()

        self.assertEqual(identity.entity_id, "genesis-001")
        self.assertIsNone(identity.name)
        self.assertEqual(identity.display_name, "Unnamed (Genesis 0.4)")
        self.assertEqual(identity.developmental_stage, "0.4")
        self.assertEqual(identity.creator.preferred_title, "Creator")
        self.assertGreaterEqual(len(identity.core_facts), 1)
        self.assertGreaterEqual(len(identity.foundational_principles), 1)

    def test_missing_required_field_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "identity.json"
            bad_file.write_text(json.dumps({"entity_id": "x"}), encoding="utf-8")

            with self.assertRaises(ValueError):
                IdentityStore(bad_file).load()


if __name__ == "__main__":
    unittest.main()
