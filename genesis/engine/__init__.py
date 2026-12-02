"""Model-independent conversational engine adapters."""

from genesis.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from genesis.engine.factory import create_adapter

__all__ = [
    "ChatMessage",
    "EngineError",
    "EngineResponse",
    "ModelAdapter",
    "create_adapter",
]
