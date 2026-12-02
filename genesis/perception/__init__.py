"""Perception module foundation (Phases 4-5: voice, screen, and shared files)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class PerceptionEvent:
    """A single sensory observation produced by a perception provider."""

    modality: str  # e.g., "audio", "screen", "file"
    summary: str
    timestamp: str


class PerceptionProvider(ABC):
    """Interface for future sensory inputs (microphone, screen, shared folders)."""

    modality: str

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this sensory channel is configured and permitted."""

    @abstractmethod
    def capture(self) -> PerceptionEvent | None:
        """Capture a single observation when explicitly permitted."""
