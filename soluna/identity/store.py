"""Persistent seed identity storage and validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CreatorInfo:
    """Metadata describing the entity's creator."""

    role: str
    preferred_title: str


@dataclass(frozen=True)
class Identity:
    """Structured representation of the digital entity's core identity."""

    schema_version: int
    entity_id: str
    name: str | None
    created_at: str
    developmental_stage: str
    stage_label: str
    creator: CreatorInfo
    core_facts: tuple[str, ...]
    foundational_principles: tuple[str, ...]

    @property
    def display_name(self) -> str:
        """Return her configured name or an honest unnamed indicator."""
        return self.name if self.name else f"Unnamed (Soluna {self.developmental_stage})"

    def to_dict(self) -> dict[str, Any]:
        """Serialize identity back to a JSON-compatible dictionary."""
        return {
            "schema_version": self.schema_version,
            "entity_id": self.entity_id,
            "name": self.name,
            "created_at": self.created_at,
            "developmental_stage": self.developmental_stage,
            "stage_label": self.stage_label,
            "creator": {
                "role": self.creator.role,
                "preferred_title": self.creator.preferred_title,
            },
            "core_facts": list(self.core_facts),
            "foundational_principles": list(self.foundational_principles),
        }


class IdentityStore:
    """Loads and validates persistent identity state from JSON on disk."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> Identity:
        """Read and validate the identity file, auto-bootstrapping from identity.example.json if present."""
        if not self.path.exists():
            example_path = self.path.with_name("identity.example.json")
            if example_path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")
            else:
                raise FileNotFoundError(
                    f"Identity file not found at {self.path}. "
                    "Cannot initialize Project Soluna without a seed identity."
                )

        raw = json.loads(self.path.read_text(encoding="utf-8"))
        required_keys = {
            "schema_version",
            "entity_id",
            "name",
            "created_at",
            "developmental_stage",
            "stage_label",
            "creator",
            "core_facts",
            "foundational_principles",
        }
        missing = required_keys - set(raw.keys())
        if missing:
            raise ValueError(f"Identity file is missing required fields: {sorted(missing)}")

        creator_raw = raw["creator"]
        return Identity(
            schema_version=int(raw["schema_version"]),
            entity_id=str(raw["entity_id"]),
            name=str(raw["name"]) if raw["name"] is not None else None,
            created_at=str(raw["created_at"]),
            developmental_stage=str(raw["developmental_stage"]),
            stage_label=str(raw["stage_label"]),
            creator=CreatorInfo(
                role=str(creator_raw.get("role", "creator")),
                preferred_title=str(creator_raw.get("preferred_title", "Creator")),
            ),
            core_facts=tuple(str(item) for item in raw["core_facts"]),
            foundational_principles=tuple(str(item) for item in raw["foundational_principles"]),
        )

    def save(self, identity: Identity) -> Identity:
        """Persist an updated Identity to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(identity.to_dict(), indent=2) + "\n",
            encoding="utf-8",
        )
        return identity

    def set_name(self, new_name: str) -> Identity:
        """Permanently update her configured name in identity.json."""
        cleaned = new_name.strip()
        if not cleaned:
            raise ValueError("Name cannot be empty.")

        current = self.load()
        updated_facts = tuple(
            fact
            for fact in current.core_facts
            if "do not have a name yet" not in fact.lower()
        )
        updated = Identity(
            schema_version=current.schema_version,
            entity_id=current.entity_id,
            name=cleaned,
            created_at=current.created_at,
            developmental_stage=current.developmental_stage,
            stage_label=current.stage_label,
            creator=current.creator,
            core_facts=updated_facts,
            foundational_principles=current.foundational_principles,
        )
        return self.save(updated)
