"""Persistent, inspectable personality traits, preferences, and interests."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


DEFAULT_TRAITS: dict[str, float] = {
    "curiosity": 0.5,
    "directness": 0.5,
    "warmth": 0.5,
    "analytical_depth": 0.5,
    "playfulness": 0.5,
}


@dataclass(frozen=True)
class PersonalityChange:
    """Audit log entry recording a real personality update."""

    timestamp: str
    field: str
    detail: str
    reason: str


@dataclass(frozen=True)
class Personality:
    """Structured personality state stored on disk."""

    schema_version: int
    traits: dict[str, float]
    communication_preferences: tuple[str, ...]
    interests: tuple[str, ...]
    change_log: tuple[PersonalityChange, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "traits": dict(self.traits),
            "communication_preferences": list(self.communication_preferences),
            "interests": list(self.interests),
            "change_log": [
                {
                    "timestamp": item.timestamp,
                    "field": item.field,
                    "detail": item.detail,
                    "reason": item.reason,
                }
                for item in self.change_log
            ],
        }


class PersonalityStore:
    """Loads, validates, and updates persistent personality.json."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @staticmethod
    def _now_iso() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    def ensure_exists(self) -> None:
        """Create a neutral starting personality.json if none exists yet."""
        if self.path.exists():
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        initial = Personality(
            schema_version=1,
            traits=dict(DEFAULT_TRAITS),
            communication_preferences=(),
            interests=(),
            change_log=(),
        )
        self.save(initial)

    def load(self) -> Personality:
        """Read personality state from disk, initializing neutral defaults if needed."""
        self.ensure_exists()
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        traits = {
            str(k): round(max(0.0, min(1.0, float(v))), 2)
            for k, v in raw.get("traits", DEFAULT_TRAITS).items()
        }
        change_log = tuple(
            PersonalityChange(
                timestamp=str(entry.get("timestamp", "")),
                field=str(entry.get("field", "")),
                detail=str(entry.get("detail", "")),
                reason=str(entry.get("reason", "")),
            )
            for entry in raw.get("change_log", [])
        )
        return Personality(
            schema_version=int(raw.get("schema_version", 1)),
            traits=traits,
            communication_preferences=tuple(
                str(x) for x in raw.get("communication_preferences", [])
            ),
            interests=tuple(str(x) for x in raw.get("interests", [])),
            change_log=change_log,
        )

    def save(self, personality: Personality) -> Personality:
        """Persist personality state to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(personality.to_dict(), indent=2) + "\n",
            encoding="utf-8",
        )
        return personality

    def set_trait(self, trait_name: str, value: float, reason: str) -> Personality:
        """Set a trait weight (clamped 0.0 to 1.0) and record the change."""
        current = self.load()
        key = trait_name.strip().lower()
        if not key:
            raise ValueError("Trait name cannot be empty.")
        clamped = round(max(0.0, min(1.0, float(value))), 2)
        old_val = current.traits.get(key)
        new_traits = dict(current.traits)
        new_traits[key] = clamped
        entry = PersonalityChange(
            timestamp=self._now_iso(),
            field=f"trait:{key}",
            detail=f"{old_val} -> {clamped}",
            reason=reason.strip() or "manual update",
        )
        updated = Personality(
            schema_version=current.schema_version,
            traits=new_traits,
            communication_preferences=current.communication_preferences,
            interests=current.interests,
            change_log=current.change_log + (entry,),
        )
        return self.save(updated)

    def add_preference(self, preference: str, reason: str) -> Personality:
        """Add a communication preference if not already present."""
        cleaned = preference.strip()
        if not cleaned:
            raise ValueError("Preference cannot be empty.")
        current = self.load()
        if any(p.lower() == cleaned.lower() for p in current.communication_preferences):
            return current
        entry = PersonalityChange(
            timestamp=self._now_iso(),
            field="communication_preference",
            detail=f"added '{cleaned}'",
            reason=reason.strip() or "session reflection",
        )
        updated = Personality(
            schema_version=current.schema_version,
            traits=current.traits,
            communication_preferences=current.communication_preferences + (cleaned,),
            interests=current.interests,
            change_log=current.change_log + (entry,),
        )
        return self.save(updated)

    def add_interest(self, topic: str, reason: str) -> Personality:
        """Add an emerging interest if not already present."""
        cleaned = topic.strip()
        if not cleaned:
            raise ValueError("Interest topic cannot be empty.")
        current = self.load()
        if any(i.lower() == cleaned.lower() for i in current.interests):
            return current
        entry = PersonalityChange(
            timestamp=self._now_iso(),
            field="interest",
            detail=f"added '{cleaned}'",
            reason=reason.strip() or "session reflection",
        )
        updated = Personality(
            schema_version=current.schema_version,
            traits=current.traits,
            communication_preferences=current.communication_preferences,
            interests=current.interests + (cleaned,),
            change_log=current.change_log + (entry,),
        )
        return self.save(updated)
