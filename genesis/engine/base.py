"""Base abstractions for swappable language model adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class EngineError(RuntimeError):
    """Raised when the language engine fails to generate a response."""


@dataclass(frozen=True)
class ChatMessage:
    """Model-neutral representation of a single message in working context."""

    role: str  # "user" or "assistant"
    content: str


@dataclass(frozen=True)
class EngineResponse:
    """Model-neutral response returned by any ModelAdapter."""

    text: str
    provider: str
    model: str


class ModelAdapter(ABC):
    """Unified interface separating Genesis cognition from specific LLM providers."""

    provider_name: str
    model_name: str

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        messages: list[ChatMessage],
        temperature: float = 0.7,
    ) -> EngineResponse:
        """Generate a response from the underlying language model."""
