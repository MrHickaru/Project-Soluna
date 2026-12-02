"""Local ComfyUI REST API client for image generation and photo editing."""

from __future__ import annotations

import json
import mimetypes
import os
import random
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from soluna.engine.base import EngineError


def ensure_comfyui_running(
    base_url: str = "http://localhost:8188",
    comfyui_dir: Path | None = None,
) -> bool:
    """Start local ComfyUI silently in the background if installed and not already running."""
    client = ComfyUIClient(base_url=base_url)
    if client.is_reachable(timeout=1.5):
        return True

    if "localhost" not in base_url and "127.0.0.1" not in base_url:
        return False

    install_dir = comfyui_dir or (Path.home() / "ComfyUI")
    main_py = install_dir / "main.py"
    venv_python = install_dir / ".venv" / "Scripts" / "python.exe"
    if not main_py.exists() or not venv_python.exists():
        return False

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        [str(venv_python), str(main_py), "--listen", "127.0.0.1", "--port", "8188"],
        cwd=str(install_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
    )

    for _ in range(30):
        time.sleep(0.5)
        if client.is_reachable(timeout=1.5):
            return True
    return False


class ComfyUIClient:
    """Zero-dependency client for a local ComfyUI server (default http://localhost:8188)."""

    def __init__(
        self,
        base_url: str = "http://localhost:8188",
        checkpoint: str | None = None,
        timeout_seconds: int = 180,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.checkpoint = checkpoint
        self.timeout_seconds = timeout_seconds

    def is_reachable(self, timeout: float = 1.5) -> bool:
        """Return True if the local ComfyUI server is running and responsive."""
        try:
            with urllib.request.urlopen(f"{self.base_url}/system_stats", timeout=timeout) as resp:
                return resp.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            return False

    def resolve_checkpoint(self) -> str:
        """Return configured checkpoint or auto-select the first installed checkpoint in ComfyUI."""
        if self.checkpoint:
            return self.checkpoint
        try:
            with urllib.request.urlopen(
                f"{self.base_url}/object_info/CheckpointLoaderSimple",
                timeout=5,
            ) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choices = (
                data.get("CheckpointLoaderSimple", {})
                .get("input", {})
                .get("required", {})
                .get("ckpt_name", [[]])[0]
            )
            if choices:
                return str(choices[0])
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, ValueError):
            pass
        raise EngineError(
            "No ComfyUI checkpoint found. Install a checkpoint (e.g. SDXL or FLUX) in ComfyUI "
            "or set COMFYUI_CHECKPOINT in .env."
        )

    def _upload_image(self, image_path: Path) -> str:
        """Upload a local image to ComfyUI's input directory and return its server filename."""
        boundary = f"----SolunaBoundary{uuid.uuid4().hex}"
        mime_type = mimetypes.guess_type(image_path.name)[0] or "image/png"
        file_bytes = image_path.read_bytes()

        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="{image_path.name}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        req = urllib.request.Request(
            f"{self.base_url}/upload/image",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return str(data["name"])
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as exc:
            raise EngineError(f"Failed to upload image to ComfyUI: {exc}") from exc

    def _queue_and_fetch(self, workflow: dict[str, Any], output_dir: Path, prefix: str) -> Path:
        """Submit a ComfyUI workflow, wait for completion, and save the first output image."""
        client_id = uuid.uuid4().hex
        payload = json.dumps({"prompt": workflow, "client_id": client_id}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/prompt",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                queued = json.loads(resp.read().decode("utf-8"))
            prompt_id = str(queued["prompt_id"])
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as exc:
            raise EngineError(f"Failed to queue ComfyUI prompt: {exc}") from exc

        deadline = time.time() + self.timeout_seconds
        image_info: dict[str, Any] | None = None
        while time.time() < deadline:
            time.sleep(1.0)
            try:
                with urllib.request.urlopen(f"{self.base_url}/history/{prompt_id}", timeout=10) as resp:
                    history = json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                continue

            entry = history.get(prompt_id)
            if not entry:
                continue
            outputs = entry.get("outputs", {})
            for node_out in outputs.values():
                images = node_out.get("images", [])
                if images:
                    image_info = images[0]
                    break
            if image_info:
                break

        if not image_info:
            raise EngineError("ComfyUI timed out or returned no image output.")

        query = urllib.parse.urlencode(
            {
                "filename": image_info["filename"],
                "subfolder": image_info.get("subfolder", ""),
                "type": image_info.get("type", "output"),
            }
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = output_dir / f"{prefix}_{timestamp}.png"
        try:
            with urllib.request.urlopen(f"{self.base_url}/view?{query}", timeout=30) as resp:
                dest.write_bytes(resp.read())
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise EngineError(f"Failed to download image from ComfyUI: {exc}") from exc
        return dest

    def generate_image(
        self,
        prompt: str,
        output_dir: Path,
        negative_prompt: str = "blurry, low quality, distorted, watermark",
        width: int = 1024,
        height: int = 1024,
        steps: int = 15,
        cfg: float = 6.5,
    ) -> Path:
        """Generate a new image from a text prompt using fast SDXL in ComfyUI."""
        ckpt = self.resolve_checkpoint()
        seed = random.randint(1, 2**31 - 1)
        workflow: dict[str, Any] = {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": steps,
                    "cfg": cfg,
                    "sampler_name": "dpmpp_2m",
                    "scheduler": "karras",
                    "denoise": 1.0,
                    "model": ["4", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": ["5", 0],
                },
            },
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "5": {
                "class_type": "EmptyLatentImage",
                "inputs": {"width": width, "height": height, "batch_size": 1},
            },
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt, "clip": ["4", 1]}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {
                "class_type": "SaveImage",
                "inputs": {"filename_prefix": "soluna", "images": ["8", 0]},
            },
        }
        return self._queue_and_fetch(workflow, output_dir, prefix="img")

    def edit_image(
        self,
        source_image_path: Path,
        prompt: str,
        output_dir: Path,
        negative_prompt: str = "blurry, low quality, distorted, watermark",
        denoise: float = 0.45,
        steps: int = 18,
        cfg: float = 6.5,
    ) -> Path:
        """Alter an existing photo using fast SDXL img2img (lower denoise to preserve likeness)."""
        ckpt = self.resolve_checkpoint()
        uploaded_name = self._upload_image(source_image_path)
        seed = random.randint(1, 2**31 - 1)
        workflow: dict[str, Any] = {
            "1": {"class_type": "LoadImage", "inputs": {"image": uploaded_name}},
            "2": {"class_type": "VAEEncode", "inputs": {"pixels": ["1", 0], "vae": ["4", 2]}},
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": steps,
                    "cfg": cfg,
                    "sampler_name": "dpmpp_2m",
                    "scheduler": "karras",
                    "denoise": denoise,
                    "model": ["4", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": ["2", 0],
                },
            },
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt, "clip": ["4", 1]}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {
                "class_type": "SaveImage",
                "inputs": {"filename_prefix": "soluna_edit", "images": ["8", 0]},
            },
        }
        return self._queue_and_fetch(workflow, output_dir, prefix="edit")
