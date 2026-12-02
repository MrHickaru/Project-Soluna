"""Model-independent conversational engine adapters."""

from soluna.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from soluna.engine.factory import create_adapter

__all__ = [
    "ChatMessage",
    "EngineError",
    "EngineResponse",
    "ModelAdapter",
    "create_adapter",
]
