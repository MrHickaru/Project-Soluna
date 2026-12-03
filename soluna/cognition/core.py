"""Core cognitive loop orchestrating identity, personality, memory, and language engine."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from soluna.cognition.prompt_builder import build_system_prompt, format_elapsed_time
from soluna.engine.base import ChatMessage, EngineError, EngineResponse, ModelAdapter
from soluna.engine.comfyui import ComfyUIClient
from soluna.identity.store import Identity, IdentityStore
from soluna.memory.episodic import (
    ConversationTurn,
    EpisodicMemoryStore,
    SemanticFact,
    SessionRecord,
    SessionSummary,
)
from soluna.motivation.store import MotivationStore
from soluna.perception.shared_folder import SharedFolderObserver
from soluna.personality.store import Personality, PersonalityStore


REFLECTION_SYSTEM_PROMPT = (
    "You are running post-session reflection for Project Soluna. "
    "Given a conversation transcript between the Creator and Soluna (and any internal subconscious instructions), "
    "return ONLY a valid JSON object with these exact keys:\n"
    '  "summary": string (2 to 4 concise factual sentences in third person),\n'
    '  "facts": array of objects {"category": "creator"|"self"|"shared_topic"|"preference", "content": string} '
    "(only concrete, durable facts explicitly stated; empty array if none),\n"
    '  "interests": array of short topic strings that emerged (empty array if none),\n'
    '  "preferences": array of explicit communication style preferences requested (empty array if none),\n'
    '  "perspectives": array of objects {"topic": string, "view": string, "confidence": number 0.0-1.0} '
    "(tentative conclusions or independent perspectives formed from this session; empty array if none),\n"
    '  "feedback": array of objects {"category": "style"|"accuracy"|"behavior"|"general", "note": string} '
    "(explicit corrections or feedback from the Creator; empty array if none),\n"
    '  "open_questions": array of objects {"question": string, "context": string} '
    "(up to 2 genuine follow-up questions or curiosities worth revisiting in a future session; empty array if none).\n"
    "Do not invent facts, feelings, or capabilities. Output valid JSON only."
)

VOICE_ESCALATION_ADDENDUM = (
    "\n\n## Cognitive Escalation (Internal — Active Capability)\n"
    "You DO have access to a real deeper thinking layer (Thinker) wired directly into your runtime. "
    "You are the fast conversational layer (Voice). For normal chat, respond directly and naturally. "
    "However, you MUST hand this turn to your deeper thinking layer by replying with ONLY "
    "`[ESCALATE: brief reason]` (and no other text) whenever:\n"
    "1. The Creator explicitly asks you to access, consult, or hand off to your smarter/deeper model, OR\n"
    "2. The Creator asks something requiring deep reasoning, complex technical architecture, "
    "multi-step planning, or heavy nuanced analysis."
)

THINKER_SUBCONSCIOUS_ADDENDUM = (
    "\n\n## Subconscious Dispatch (Internal)\n"
    "You are the deliberate thinking layer (Thinker). Answer the Creator directly and thoroughly. "
    "If this exchange reveals something worth deeper background reflection or memory consolidation later, "
    "you may optionally add a final line in the format: [SUBCONSCIOUS: concise instruction for background reflection]. "
    "That line will be hidden from the Creator and queued for your subconscious layer."
)

_ESCALATE_PATTERN = re.compile(r"^\s*\[ESCALATE(?::\s*(.*?))?\]\s*$", re.IGNORECASE | re.DOTALL)
_SUBCONSCIOUS_PATTERN = re.compile(r"\[SUBCONSCIOUS:\s*(.+?)\]", re.IGNORECASE)
_GENERATE_IMAGE_PATTERN = re.compile(r"\[GENERATE_IMAGE:\s*(.+?)\]", re.IGNORECASE | re.DOTALL)
_EDIT_IMAGE_PATTERN = re.compile(r"\[EDIT_IMAGE:\s*(.+?)\]", re.IGNORECASE | re.DOTALL)

IMAGE_CAPABILITY_ADDENDUM = (
    "\n\n## Local Image Generation & Photo Editing (Active Capability)\n"
    "You have a local ComfyUI image engine wired in. "
    "Whenever the Creator asks you to create/draw/generate an image, write a brief natural reply and include "
    "a line in the exact format: [GENERATE_IMAGE: detailed visual description prompt]. "
    "Whenever the Creator attaches a photo and asks you to alter/edit it, include a line in the exact format: "
    "[EDIT_IMAGE: detailed description of the edited photo]. "
    "Write rich, concrete visual prompts (subject, lighting, style, composition) inside the tag."
)


@dataclass(frozen=True)
class ReflectionResult:
    """Structured result of post-session reflection."""

    summary: SessionSummary | None
    facts_added: int
    interests_added: int
    preferences_added: int
    perspectives_updated: int = 0
    feedback_added: int = 0
    questions_added: int = 0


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
    """Coordinates a single Soluna session without coupling to any specific LLM or UI."""

    def __init__(
        self,
        identity_store: IdentityStore,
        memory_store: EpisodicMemoryStore,
        adapter: ModelAdapter,
        personality_store: PersonalityStore | None = None,
        thinker_adapter: ModelAdapter | None = None,
        subconscious_adapter: ModelAdapter | None = None,
        motivation_store: MotivationStore | None = None,
        shared_observer: SharedFolderObserver | None = None,
        image_client: ComfyUIClient | None = None,
        generated_dir: Path | None = None,
        working_memory_limit: int = 24,
        prior_summary_limit: int = 5,
    ) -> None:
        self.identity_store = identity_store
        self.memory_store = memory_store
        self.adapter = adapter
        self.thinker_adapter = thinker_adapter
        self.subconscious_adapter = subconscious_adapter
        self.personality_store = personality_store
        self.motivation_store = motivation_store or MotivationStore(memory_store.db_path)
        self.shared_observer = shared_observer
        self.image_client = image_client
        self.generated_dir = generated_dir or (memory_store.db_path.parent / "generated")
        self.working_memory_limit = working_memory_limit
        self.subconscious_queue: list[str] = []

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

    def current_system_prompt(
        self,
        now: datetime | None = None,
        recalled_turns: list[ConversationTurn] | None = None,
        include_image_capability: bool = False,
    ) -> str:
        """Render the exact system prompt used for the current state."""
        prompt = build_system_prompt(
            identity=self.identity,
            provider=self.adapter.provider_name,
            model=self.adapter.model_name,
            now=now,
            last_session_timestamp=self.last_session_timestamp,
            prior_summaries=self.prior_summaries,
            unsummarized_prior_turns=self.unsummarized_prior_turns,
            personality=self.personality,
            semantic_facts=self.list_facts(),
            recalled_turns=recalled_turns,
            perspectives=self.memory_store.list_perspectives(),
            feedback_items=self.memory_store.list_feedback(),
            open_questions=self.motivation_store.list_open_questions(limit=5),
            shared_files=(
                self.shared_observer.scan_text_files() if self.shared_observer else None
            ),
        )
        if include_image_capability and self.image_client is not None:
            prompt += IMAGE_CAPABILITY_ADDENDUM
        return prompt

    def generate_or_edit_image(
        self,
        user_prompt: str,
        attached_image: Path | None = None,
    ) -> Path:
        """Explicitly generate a new image or edit an attached photo via ComfyUI with VRAM handoff."""
        if self.image_client is None:
            raise EngineError(
                "Local ComfyUI image engine is not running yet. Wait a few seconds and try again."
            )
        cleaned = user_prompt.strip()
        if not cleaned:
            raise ValueError("Image prompt cannot be empty.")

        self._unload_adapters()
        if attached_image is not None and attached_image.exists():
            return self.image_client.edit_image(
                source_image_path=attached_image,
                prompt=cleaned,
                output_dir=self.generated_dir,
            )
        return self.image_client.generate_image(
            prompt=cleaned,
            output_dir=self.generated_dir,
        )

    def process_image_tags(
        self,
        response_text: str,
        attached_image: Path | None = None,
    ) -> tuple[str, Path | None]:
        """If response contains [GENERATE_IMAGE: ...] or [EDIT_IMAGE: ...], run ComfyUI with VRAM handoff."""
        if self.image_client is None:
            return response_text, None

        edit_match = _EDIT_IMAGE_PATTERN.search(response_text)
        gen_match = _GENERATE_IMAGE_PATTERN.search(response_text)
        if not edit_match and not gen_match:
            return response_text, None

        # Free Ollama VRAM before handing GPU to ComfyUI.
        self._unload_adapters()

        if edit_match and attached_image is not None and attached_image.exists():
            prompt = edit_match.group(1).strip()
            image_path = self.image_client.edit_image(
                source_image_path=attached_image,
                prompt=prompt,
                output_dir=self.generated_dir,
            )
            cleaned = _EDIT_IMAGE_PATTERN.sub("", response_text).strip()
            return cleaned, image_path

        match = gen_match or edit_match
        assert match is not None
        prompt = match.group(1).strip()
        image_path = self.image_client.generate_image(
            prompt=prompt,
            output_dir=self.generated_dir,
        )
        cleaned = _GENERATE_IMAGE_PATTERN.sub("", _EDIT_IMAGE_PATTERN.sub("", response_text)).strip()
        return cleaned, image_path

    def _unload_adapters(self) -> None:
        seen: set[int] = set()
        for adapter in (self.adapter, self.thinker_adapter, self.subconscious_adapter):
            if adapter is not None and id(adapter) not in seen:
                seen.add(id(adapter))
                unload_fn = getattr(adapter, "unload", None)
                if callable(unload_fn):
                    unload_fn()

    def respond(
        self,
        user_input: str,
        temperature: float = 0.7,
        force_thinker: bool = False,
    ) -> EngineResponse:
        """Process one user message, routing across cognitive tiers, and persist the exchange."""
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

        recalled_turns = self.memory_store.search_past_turns(
            cleaned,
            exclude_session_id=self.session.session_id,
            limit=4,
        )
        base_prompt = self.current_system_prompt(recalled_turns=recalled_turns)
        use_thinker = force_thinker and self.thinker_adapter is not None

        if not use_thinker:
            voice_prompt = (
                base_prompt + VOICE_ESCALATION_ADDENDUM
                if self.thinker_adapter is not None
                else base_prompt
            )
            response = self.adapter.generate(
                system_prompt=voice_prompt,
                messages=working_messages,
                temperature=temperature,
            )
            if self.thinker_adapter is not None and _ESCALATE_PATTERN.match(response.text):
                use_thinker = True

        if use_thinker and self.thinker_adapter is not None:
            thinker_prompt = (
                base_prompt + THINKER_SUBCONSCIOUS_ADDENDUM
                if self.subconscious_adapter is not None
                else base_prompt
            )
            raw_response = self.thinker_adapter.generate(
                system_prompt=thinker_prompt,
                messages=working_messages,
                temperature=temperature,
            )
            # Extract and queue any [SUBCONSCIOUS: ...] instructions, stripping them from user-visible text.
            instructions = _SUBCONSCIOUS_PATTERN.findall(raw_response.text)
            for instr in instructions:
                cleaned_instr = instr.strip()
                if cleaned_instr:
                    self.subconscious_queue.append(cleaned_instr)
            visible_text = _SUBCONSCIOUS_PATTERN.sub("", raw_response.text).strip()
            response = EngineResponse(
                text=visible_text or raw_response.text,
                model=raw_response.model,
                provider=raw_response.provider,
            )

        self.memory_store.add_turn(self.session.session_id, role="user", content=cleaned)
        self.memory_store.add_turn(
            self.session.session_id,
            role="assistant",
            content=response.text,
            model_used=f"{response.provider}/{response.model}",
        )
        return response

    def respond_stream(
        self,
        user_input: str,
        on_chunk: Callable[[str], None],
        temperature: float = 0.7,
        force_thinker: bool = False,
        allow_auto_escalate: bool = False,
    ) -> EngineResponse:
        """Process one user message with incremental streaming callbacks, then persist."""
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

        recalled_turns = self.memory_store.search_past_turns(
            cleaned,
            exclude_session_id=self.session.session_id,
            limit=4,
        )
        base_prompt = self.current_system_prompt(recalled_turns=recalled_turns)
        use_thinker = force_thinker and self.thinker_adapter is not None

        if not use_thinker:
            voice_prompt = (
                base_prompt + VOICE_ESCALATION_ADDENDUM
                if (allow_auto_escalate and self.thinker_adapter is not None)
                else base_prompt
            )
            chunks: list[str] = []
            buffer = ""
            streaming_started = not (allow_auto_escalate and self.thinker_adapter is not None)
            for token in self.adapter.generate_stream(
                system_prompt=voice_prompt,
                messages=working_messages,
                temperature=temperature,
            ):
                chunks.append(token)
                if streaming_started:
                    on_chunk(token)
                else:
                    buffer += token
                    stripped = buffer.lstrip()
                    # Only buffer while it could still be an [ESCALATE: ...] tag.
                    if stripped and not "[ESCALATE".startswith(stripped[:9].upper()) and not stripped.upper().startswith("[ESCALATE"):
                        streaming_started = True
                        on_chunk(buffer)
                        buffer = ""
            full_text = "".join(chunks).strip()
            if allow_auto_escalate and self.thinker_adapter is not None and _ESCALATE_PATTERN.match(full_text):
                use_thinker = True
            else:
                if not streaming_started and buffer:
                    on_chunk(buffer)
                response = EngineResponse(
                    text=full_text,
                    provider=self.adapter.provider_name,
                    model=self.adapter.model_name,
                )

        if use_thinker and self.thinker_adapter is not None:
            thinker_prompt = base_prompt
            t_chunks: list[str] = []
            for token in self.thinker_adapter.generate_stream(
                system_prompt=thinker_prompt,
                messages=working_messages,
                temperature=temperature,
            ):
                t_chunks.append(token)
                on_chunk(token)
            raw_text = "".join(t_chunks).strip()
            response = EngineResponse(
                text=raw_text,
                provider=self.thinker_adapter.provider_name,
                model=self.thinker_adapter.model_name,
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
        """Run post-session reflection (via Subconscious tier if configured) to save summary, facts, and personality updates."""
        turns = self.session_turns()
        if not turns and not self.subconscious_queue:
            return ReflectionResult(summary=None, facts_added=0, interests_added=0, preferences_added=0)

        transcript_lines = []
        for turn in turns:
            speaker = "Creator" if turn.role == "user" else self.identity.display_name
            transcript_lines.append(f"{speaker}: {turn.content}")
        transcript = "\n".join(transcript_lines)

        reflection_prompt = f"Reflect on this conversation and return JSON:\n\n{transcript}"
        if self.subconscious_queue:
            queued_block = "\n".join(f"- {item}" for item in self.subconscious_queue)
            reflection_prompt += f"\n\nInternal instructions queued by Thinker:\n{queued_block}"

        reflection_adapter = self.subconscious_adapter or self.thinker_adapter or self.adapter
        response = reflection_adapter.generate(
            system_prompt=REFLECTION_SYSTEM_PROMPT,
            messages=[
                ChatMessage(
                    role="user",
                    content=reflection_prompt,
                )
            ],
            temperature=0.2,
        )
        self.subconscious_queue.clear()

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

        perspectives_updated = 0
        for item in parsed.get("perspectives", []) or []:
            if isinstance(item, dict):
                topic = str(item.get("topic", "")).strip()
                view = str(item.get("view", "")).strip()
                if topic and view:
                    try:
                        conf = float(item.get("confidence", 0.5))
                    except (TypeError, ValueError):
                        conf = 0.5
                    self.memory_store.upsert_perspective(
                        topic=topic,
                        view=view,
                        confidence=conf,
                        source_session_id=self.session.session_id,
                    )
                    perspectives_updated += 1

        feedback_added = 0
        for item in parsed.get("feedback", []) or []:
            if isinstance(item, dict):
                cat = str(item.get("category", "general")).strip()
                note = str(item.get("note", "")).strip()
                if note:
                    before_fb = len(self.memory_store.list_feedback(limit=500))
                    self.memory_store.add_feedback(
                        category=cat,
                        note=note,
                        source_session_id=self.session.session_id,
                    )
                    if len(self.memory_store.list_feedback(limit=500)) > before_fb:
                        feedback_added += 1

        questions_added = 0
        for item in parsed.get("open_questions", []) or []:
            if isinstance(item, dict):
                q_text = str(item.get("question", "")).strip()
                q_ctx = str(item.get("context", "")).strip()
                if q_text:
                    before_q = len(self.motivation_store.list_open_questions(limit=100))
                    self.motivation_store.add_question(
                        question=q_text,
                        context=q_ctx,
                        source_session_id=self.session.session_id,
                    )
                    if len(self.motivation_store.list_open_questions(limit=100)) > before_q:
                        questions_added += 1

        return ReflectionResult(
            summary=summary,
            facts_added=facts_added,
            interests_added=interests_added,
            preferences_added=preferences_added,
            perspectives_updated=perspectives_updated,
            feedback_added=feedback_added,
            questions_added=questions_added,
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
        """Close the active session cleanly and release local model VRAM if supported."""
        self.memory_store.end_session(self.session.session_id)
        seen: set[int] = set()
        for adapter in (self.adapter, self.thinker_adapter, self.subconscious_adapter):
            if adapter is not None and id(adapter) not in seen:
                seen.add(id(adapter))
                unload_fn = getattr(adapter, "unload", None)
                if callable(unload_fn):
                    unload_fn()
