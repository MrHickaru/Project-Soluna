"""Motivation module foundation (Phase 6: internal goals and initiative)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class GoalRecord:
    """A long-term configurable or emergent goal."""

    goal_id: str
    title: str
    priority: float
    active: bool = True


class MotivationEngine(ABC):
    """Interface for future goal tracking and bounded self-initiated check-ins."""

    @abstractmethod
    def active_goals(self) -> list[GoalRecord]:
        """Return currently active goals ordered by priority."""
