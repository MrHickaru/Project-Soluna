"""Tests for optional ComfyUI image generation, photo editing, and VRAM handoff."""

from __future__ import annotations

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


class UnloadTrackingAdapter(ModelAdapter):
    def __init__(self, reply: str) -> None:
        self._reply = reply
        self.unloaded = False

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return "qwen3:8b"

    def generate(
        self,
        system_prompt: str,
        messages: Sequence[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        return EngineResponse(text=self._reply, model="qwen3:8b", provider="mock")

    def unload(self) -> None:
        self.unloaded = True


class MockComfyUIClient:
    def __init__(self) -> None:
        self.generated_prompts: list[str] = []
        self.edited_calls: list[tuple[Path, str]] = []

    def generate_image(self, prompt: str, output_dir: Path) -> Path:
        self.generated_prompts.append(prompt)
        output_dir.mkdir(parents=True, exist_ok=True)
        out = output_dir / "test_gen.png"
        out.write_bytes(b"PNG")
        return out

    def edit_image(self, source_image_path: Path, prompt: str, output_dir: Path) -> Path:
        self.edited_calls.append((source_image_path, prompt))
        output_dir.mkdir(parents=True, exist_ok=True)
        out = output_dir / "test_edit.png"
        out.write_bytes(b"PNG")
        return out


class TestImageEngineIntegration(unittest.TestCase):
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

    def test_generate_image_tag_unloads_llm_and_creates_image(self) -> None:
        adapter = UnloadTrackingAdapter("Sure!\n[GENERATE_IMAGE: neon cyberpunk street at night]")
        comfy = MockComfyUIClient()
        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=adapter,
            personality_store=self.personality_store,
            image_client=comfy,  # type: ignore[arg-type]
            generated_dir=self.root / "generated",
        )
        cleaned, img_path = core.process_image_tags(
            "Sure!\n[GENERATE_IMAGE: neon cyberpunk street at night]"
        )
        self.assertTrue(adapter.unloaded)
        self.assertEqual(cleaned, "Sure!")
        self.assertIsNotNone(img_path)
        self.assertEqual(comfy.generated_prompts, ["neon cyberpunk street at night"])

    def test_edit_image_tag_edits_attached_photo(self) -> None:
        adapter = UnloadTrackingAdapter("Done!\n[EDIT_IMAGE: golden hour sunset lighting]")
        comfy = MockComfyUIClient()
        photo = self.root / "me.jpg"
        photo.write_bytes(b"JPG")
        core = CognitionCore(
            identity_store=self.identity_store,
            memory_store=self.memory_store,
            adapter=adapter,
            personality_store=self.personality_store,
            image_client=comfy,  # type: ignore[arg-type]
            generated_dir=self.root / "generated",
        )
        cleaned, img_path = core.process_image_tags(
            "Done!\n[EDIT_IMAGE: golden hour sunset lighting]",
            attached_image=photo,
        )
        self.assertTrue(adapter.unloaded)
        self.assertEqual(cleaned, "Done!")
        self.assertIsNotNone(img_path)
        self.assertEqual(comfy.edited_calls, [(photo, "golden hour sunset lighting")])


if __name__ == "__main__":
    unittest.main()
