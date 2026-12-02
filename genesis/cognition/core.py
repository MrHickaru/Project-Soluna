"""Core cognitive loop orchestrating identity, personality, memory, and language engine."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from genesis.cognition.prompt_builder import build_system_prompt, format_elapsed_time
from genesis.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from genesis.identity.store import Identity, IdentityStore
from genesis.memory.episodic import (
    ConversationTurn,
    EpisodicMemoryStore,
    SemanticFact,
    SessionRecord,
    SessionSummary,
)
from genesis.personality.store import Personality, PersonalityStore


REFLECTION_SYSTEM_PROMPT = (
    "You are running post-session reflection for Project Genesis. "
    "Given a conversation transcript between the Creator and Genesis, return ONLY a valid JSON object "
    "with these exact keys:\n"
    '  "summary": string (2 to 4 concise factual sentences in third person),\n'
    '  "facts": array of objects {"category": "creator"|"self"|"shared_topic"|"preference", "content": string} '
    "(only concrete, durable facts explicitly stated; empty array if none),\n"
    '  "interests": array of short topic strings that emerged (empty array if none),\n'
    '  "preferences": array of explicit communication style preferences requested (empty array if none).\n'
    "Do not invent facts, feelings, or capabilities. Output valid JSON only."
)


@dataclass(frozen=True)
class ReflectionResult:
    """Structured result of post-session reflection."""

    summary: SessionSummary | None
    facts_added: int
    interests_added: int
    preferences_added: int


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Best-effort extraction of a JSON object from model output."""
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


class CognitionCore:
    """Coordinates a single Genesis session without coupling to any specific LLM or UI."""

    def __init__(
        self,
        identity_store: IdentityStore,
        memory_store: EpisodicMemoryStore,
        adapter: ModelAdapter,
        personality_store: PersonalityStore | None = None,
        working_memory_limit: int = 24,
        prior_summary_limit: int = 5,
    ) -> None:
        self.identity_store = identity_store
        self.memory_store = memory_store
        self.adapter = adapter
        self.personality_store = personality_store
        self.working_memory_limit = working_memory_limit

        self.identity: Identity = self.identity_store.load()
        self.personality: Personality | None = (
            self.personality_store.load() if self.personality_store else None
        )
        self.session: SessionRecord = self.memory_store.start_session(
            stage=self.identity.developmental_stage,
            provider=self.adapter.provider_name,
            model=self.adapter.model_name,
        )

        # Load real cross-session continuity context from prior sessions.
        self.last_prior_session: SessionRecord | None = self.memory_store.get_last_prior_session(
            exclude_session_id=self.session.session_id
        )
        self.prior_summaries: list[SessionSummary] = self.memory_store.get_recent_summaries(
            limit=prior_summary_limit,
            exclude_session_id=self.session.session_id,
        )
        self.unsummarized_prior_turns: list[ConversationTurn] = []
        if self.last_prior_session and not self.memory_store.has_summary(
            self.last_prior_session.session_id
        ):
            self.unsummarized_prior_turns = self.memory_store.get_session_turns(
                self.last_prior_session.session_id,
                limit=6,
            )

    @property
    def last_session_timestamp(self) -> str | None:
        """Timestamp of when the previous conversation ended (or started)."""
        if not self.last_prior_session:
            return None
        return self.last_prior_session.ended_at or self.last_prior_session.started_at

    def elapsed_since_last_session(self, now: datetime | None = None) -> str:
        """Human-readable elapsed time since the previous conversation."""
        return format_elapsed_time(self.last_session_timestamp, now or datetime.now().astimezone())

    def set_name(self, new_name: str) -> Identity:
        """Permanently update her name in identity.json and in-memory state."""
        self.identity = self.identity_store.set_name(new_name)
        return self.identity

    def set_trait(self, trait_name: str, value: float, reason: str = "creator adjustment") -> Personality:
        """Update a personality trait weight on disk and in memory."""
        if not self.personality_store:
            raise RuntimeError("PersonalityStore is not configured.")
        self.personality = self.personality_store.set_trait(trait_name, value, reason)
        return self.personality

    def list_facts(self, limit: int = 50) -> list[SemanticFact]:
        """Return all stored long-term semantic facts."""
        return self.memory_store.list_facts(limit=limit)

    def add_fact(self, category: str, content: str) -> SemanticFact:
        """Manually add a structured long-term fact."""
        return self.memory_store.add_fact(
            category=category,
            content=content,
            source_session_id=self.session.session_id,
        )

    def delete_fact(self, fact_id: int) -> bool:
        """Remove a stored long-term fact by ID."""
        return self.memory_store.delete_fact(fact_id)

    def current_system_prompt(self, now: datetime | None = None) -> str:
        """Render the exact system prompt used for the current state."""
        return build_system_prompt(
            identity=self.identity,
            provider=self.adapter.provider_name,
            model=self.adapter.model_name,
            now=now,
            last_session_timestamp=self.last_session_timestamp,
            prior_summaries=self.prior_summaries,
            unsummarized_prior_turns=self.unsummarized_prior_turns,
            personality=self.personality,
            semantic_facts=self.list_facts(),
        )

    def respond(self, user_input: str, temperature: float = 0.7) -> EngineResponse:
        """Process one user message, query the language engine, and persist the exchange."""
        cleaned = user_input.strip()
        if not cleaned:
            raise ValueError("User input cannot be empty.")

        history_turns = self.memory_store.get_session_turns(
            self.session.session_id,
            limit=self.working_memory_limit,
        )
        working_messages = [
            ChatMessage(role=turn.role, content=turn.content)
            for turn in history_turns
            if turn.role in ("user", "assistant")
        ]
        working_messages.append(ChatMessage(role="user", content=cleaned))

        system_prompt = self.current_system_prompt()
        response = self.adapter.generate(
            system_prompt=system_prompt,
            messages=working_messages,
            temperature=temperature,
        )

        self.memory_store.add_turn(self.session.session_id, role="user", content=cleaned)
        self.memory_store.add_turn(
            self.session.session_id,
            role="assistant",
            content=response.text,
            model_used=f"{response.provider}/{response.model}",
        )
        return response

    def session_turns(self) -> list[ConversationTurn]:
        """Return all persisted turns for the active session."""
        return self.memory_store.get_session_turns(self.session.session_id)

    def reflect_on_session(self) -> ReflectionResult:
        """Run post-session reflection to save a summary, long-term facts, and personality updates."""
        turns = self.session_turns()
        if not turns:
            return ReflectionResult(summary=None, facts_added=0, interests_added=0, preferences_added=0)

        transcript_lines = []
        for turn in turns:
            speaker = "Creator" if turn.role == "user" else self.identity.display_name
            transcript_lines.append(f"{speaker}: {turn.content}")
        transcript = "\n".join(transcript_lines)

        response = self.adapter.generate(
            system_prompt=REFLECTION_SYSTEM_PROMPT,
            messages=[
                ChatMessage(
                    role="user",
                    content=f"Reflect on this conversation and return JSON:\n\n{transcript}",
                )
            ],
            temperature=0.2,
        )

        parsed = _extract_json_object(response.text)
        if not parsed:
            # Fallback: store raw response as summary if model returned plain text
            summary = self.memory_store.save_session_summary(self.session.session_id, response.text)
            return ReflectionResult(summary=summary, facts_added=0, interests_added=0, preferences_added=0)

        summary_text = str(parsed.get("summary", "")).strip()
        summary = (
            self.memory_store.save_session_summary(self.session.session_id, summary_text)
            if summary_text
            else None
        )

        facts_added = 0
        for item in parsed.get("facts", []) or []:
            if isinstance(item, dict):
                cat = str(item.get("category", "shared_topic")).strip()
                content = str(item.get("content", "")).strip()
                if content:
                    before_count = len(self.list_facts(limit=500))
                    self.memory_store.add_fact(cat, content, source_session_id=self.session.session_id)
                    if len(self.list_facts(limit=500)) > before_count:
                        facts_added += 1

        interests_added = 0
        preferences_added = 0
        if self.personality_store:
            reason = f"reflection from session {self.session.session_id}"
            for topic in parsed.get("interests", []) or []:
                cleaned_topic = str(topic).strip()
                if cleaned_topic:
                    prev_len = len(self.personality.interests) if self.personality else 0
                    self.personality = self.personality_store.add_interest(cleaned_topic, reason)
                    if len(self.personality.interests) > prev_len:
                        interests_added += 1

            for pref in parsed.get("preferences", []) or []:
                cleaned_pref = str(pref).strip()
                if cleaned_pref:
                    prev_len = len(self.personality.communication_preferences) if self.personality else 0
                    self.personality = self.personality_store.add_preference(cleaned_pref, reason)
                    if len(self.personality.communication_preferences) > prev_len:
                        preferences_added += 1

        return ReflectionResult(
            summary=summary,
            facts_added=facts_added,
            interests_added=interests_added,
            preferences_added=preferences_added,
        )

    def summarize_and_close(self) -> SessionSummary | None:
        """Run reflection (saving summary + facts + personality updates) and close cleanly."""
        result = self.reflect_and_close()
        return result.summary

    def reflect_and_close(self) -> ReflectionResult:
        """Run full post-session reflection and close the session cleanly."""
        result = ReflectionResult(summary=None, facts_added=0, interests_added=0, preferences_added=0)
        try:
            result = self.reflect_on_session()
        except EngineError:
            pass
        finally:
            self.close()
        return result

    def close(self) -> None:
        """Close the active session cleanly."""
        self.memory_store.end_session(self.session.session_id)
