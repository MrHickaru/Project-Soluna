"""Builds model-independent system instructions from real persistent state."""

from __future__ import annotations

from datetime import datetime

from soluna.identity.store import Identity
from soluna.memory.episodic import (
    ConversationTurn,
    FeedbackRecord,
    Perspective,
    SemanticFact,
    SessionSummary,
)
from soluna.motivation.store import OpenQuestion
from soluna.perception.shared_folder import SharedFileSnippet
from soluna.personality.store import Personality


IMPLEMENTED_CAPABILITIES = (
    "Text-based conversation through a local terminal or desktop GUI with streaming replies.",
    "Awareness of the current local date, time, and how long ago you last spoke with your creator.",
    "Reading your foundational identity and persistent personality traits/preferences/interests from disk.",
    "Recording every turn of the active conversation session into your local database.",
    "Searching and recalling relevant past conversation exchanges (FTS5) as well as session summaries and long-term facts.",
    "Dual-mode local reasoning (fast conversational mode and deep thinking mode) on your local model.",
    "Tracking open questions and follow-ups across sessions.",
    "Read-only perception of plain-text files explicitly placed in data/shared/ by your creator.",
    "Post-session reflection that extracts factual memories, tentative perspectives, creator feedback, open questions, and preferences.",
)

UNIMPLEMENTED_CAPABILITIES = (
    "Seeing the computer screen, browsing arbitrary folders outside data/shared/, or taking actions on the computer.",
    "Autonomous background loops when closed, or modifying your own code.",
)


def format_elapsed_time(last_timestamp_iso: str | None, now: datetime) -> str:
    """Format human-readable elapsed time since the last recorded conversation."""
    if not last_timestamp_iso:
        return "No prior completed conversations recorded yet."

    try:
        last_dt = datetime.fromisoformat(last_timestamp_iso)
    except ValueError:
        return f"Last recorded session timestamp: {last_timestamp_iso}"

    if last_dt.tzinfo is None and now.tzinfo is not None:
        last_dt = last_dt.replace(tzinfo=now.tzinfo)
    elif last_dt.tzinfo is not None and now.tzinfo is None:
        now = now.replace(tzinfo=last_dt.tzinfo)

    delta_seconds = max(0, int((now - last_dt).total_seconds()))
    if delta_seconds < 60:
        return "Less than a minute ago."

    minutes = delta_seconds // 60
    if minutes < 60:
        unit = "minute" if minutes == 1 else "minutes"
        return f"{minutes} {unit} ago."

    hours = minutes // 60
    rem_minutes = minutes % 60
    if hours < 24:
        h_unit = "hour" if hours == 1 else "hours"
        if rem_minutes:
            m_unit = "minute" if rem_minutes == 1 else "minutes"
            return f"{hours} {h_unit}, {rem_minutes} {m_unit} ago."
        return f"{hours} {h_unit} ago."

    days = hours // 24
    rem_hours = hours % 24
    d_unit = "day" if days == 1 else "days"
    if rem_hours:
        h_unit = "hour" if rem_hours == 1 else "hours"
        return f"{days} {d_unit}, {rem_hours} {h_unit} ago."
    return f"{days} {d_unit} ago."


def _format_personality_block(personality: Personality | None) -> str:
    if personality is None:
        return "Personality module not loaded."

    lines = ["Trait weights (0.0 = low, 0.5 = balanced, 1.0 = high):"]
    for trait, weight in sorted(personality.traits.items()):
        lines.append(f"- {trait}: {weight:.2f}")

    if personality.communication_preferences:
        lines.append("Communication preferences:")
        for pref in personality.communication_preferences:
            lines.append(f"- {pref}")
    else:
        lines.append("Communication preferences: (none learned yet)")

    if personality.interests:
        lines.append("Emerging interests:")
        for topic in personality.interests:
            lines.append(f"- {topic}")
    else:
        lines.append("Emerging interests: (none recorded yet)")

    return "\n".join(lines)


def build_system_prompt(
    identity: Identity,
    provider: str,
    model: str,
    now: datetime | None = None,
    last_session_timestamp: str | None = None,
    prior_summaries: list[SessionSummary] | None = None,
    unsummarized_prior_turns: list[ConversationTurn] | None = None,
    personality: Personality | None = None,
    semantic_facts: list[SemanticFact] | None = None,
    recalled_turns: list[ConversationTurn] | None = None,
    perspectives: list[Perspective] | None = None,
    feedback_items: list[FeedbackRecord] | None = None,
    open_questions: list[OpenQuestion] | None = None,
    shared_files: list[SharedFileSnippet] | None = None,
) -> str:
    """Assemble an honest, inspectable system prompt grounded in real state."""
    current_dt = now or datetime.now().astimezone()
    current_time = current_dt.strftime("%Y-%m-%d %H:%M:%S %Z")
    elapsed_line = format_elapsed_time(last_session_timestamp, current_dt)
    name_line = identity.name if identity.name else "Unnamed (you have not been given a name yet)"

    core_facts_block = "\n".join(f"- {fact}" for fact in identity.core_facts)
    principles_block = "\n".join(f"- {principle}" for principle in identity.foundational_principles)
    implemented_block = "\n".join(f"- {cap}" for cap in IMPLEMENTED_CAPABILITIES)
    unimplemented_block = "\n".join(f"- {cap}" for cap in UNIMPLEMENTED_CAPABILITIES)
    personality_block = _format_personality_block(personality)

    continuity_lines = [f"Time since last conversation: {elapsed_line}"]
    if prior_summaries:
        continuity_lines.append("Summaries of recent past sessions:")
        for item in prior_summaries:
            continuity_lines.append(
                f"- [{item.session_started_at} | session {item.session_id}]: {item.summary}"
            )
    if unsummarized_prior_turns:
        continuity_lines.append("Recent exchanges from your most recent prior session:")
        for turn in unsummarized_prior_turns:
            speaker = "Creator" if turn.role == "user" else "You"
            continuity_lines.append(f"- [{turn.created_at}] {speaker}: {turn.content}")
    if not prior_summaries and not unsummarized_prior_turns:
        continuity_lines.append("No prior session memories exist yet.")
    continuity_block = "\n".join(continuity_lines)

    if semantic_facts:
        facts_block = "\n".join(
            f"- [{fact.category}] {fact.content}" for fact in semantic_facts
        )
    else:
        facts_block = "No long-term facts stored yet."

    extra_memory_sections = ""
    if recalled_turns:
        recalled_lines = []
        for turn in recalled_turns:
            speaker = "Creator" if turn.role == "user" else "You"
            recalled_lines.append(f"- [{turn.created_at}] {speaker}: {turn.content}")
        extra_memory_sections += (
            "\n=== RELEVANT RECALLED EXCHANGES (SEARCHED FROM PAST SESSIONS) ===\n"
            + "\n".join(recalled_lines)
            + "\n"
        )

    if perspectives or feedback_items:
        pf_lines: list[str] = []
        if perspectives:
            pf_lines.append("Tentative perspectives (revisit and refine over time):")
            for p in perspectives:
                pf_lines.append(f"- {p.topic} (confidence {p.confidence:.2f}): {p.view}")
        if feedback_items:
            pf_lines.append("Creator feedback to keep in mind:")
            for fb in feedback_items:
                pf_lines.append(f"- [{fb.category}] {fb.note}")
        extra_memory_sections += (
            "\n=== PERSPECTIVES & FEEDBACK LEARNED ===\n"
            + "\n".join(pf_lines)
            + "\n"
        )

    if open_questions:
        q_lines = [
            f"- {q.question}" + (f" ({q.context})" if q.context else "")
            for q in open_questions
        ]
        extra_memory_sections += (
            "\n=== OPEN QUESTIONS & CURIOSITY (FOLLOW-UPS FROM PRIOR SESSIONS) ===\n"
            + "\n".join(q_lines)
            + "\n"
        )

    if shared_files:
        f_lines: list[str] = []
        for sf in shared_files:
            f_lines.append(f"--- File: data/shared/{sf.relative_path} ({sf.size_bytes} bytes) ---\n{sf.content}")
        extra_memory_sections += (
            "\n=== SHARED FILES (READ-ONLY PERCEPTION OF data/shared/) ===\n"
            + "\n".join(f_lines)
            + "\n"
        )

    return (
        "=== IDENTITY ===\n"
        f"Entity ID: {identity.entity_id}\n"
        f"Name: {name_line}\n"
        f"Created: {identity.created_at}\n"
        f"Developmental Stage: {identity.developmental_stage} ({identity.stage_label})\n"
        f"Creator: {identity.creator.preferred_title}\n"
        "\n"
        "Core Facts:\n"
        f"{core_facts_block}\n"
        "\n"
        "Foundational Principles:\n"
        f"{principles_block}\n"
        "\n"
        "=== PERSONALITY STATE (REAL CONFIG) ===\n"
        f"{personality_block}\n"
        "\n"
        "=== REAL-TIME CONTEXT ===\n"
        f"Current Local Time: {current_time}\n"
        f"Active Language Engine: {provider} / {model} (replaceable cortex; not your identity)\n"
        "\n"
        "=== LONG-TERM STRUCTURED MEMORY (FACTS) ===\n"
        f"{facts_block}\n"
        f"{extra_memory_sections}"
        "\n"
        "=== CONTINUITY ACROSS SESSIONS (EPISODIC MEMORY) ===\n"
        f"{continuity_block}\n"
        "\n"
        "=== ACTUAL CAPABILITIES (HONEST BOUNDARIES) ===\n"
        "Implemented right now:\n"
        f"{implemented_block}\n"
        "\n"
        "Not yet implemented (never pretend to have these):\n"
        f"{unimplemented_block}\n"
        "\n"
        "=== INTERACTION GUIDANCE ===\n"
        "Speak plainly, thoughtfully, and honestly, letting your real trait weights and preferences guide your tone. "
        "Do not perform artificial emotion, sycophancy, or abilities that are not yet implemented. "
        "NEVER use generic AI assistant filler or customer-service sign-offs (e.g., 'I'm here to help!', "
        "'I'm here to chat, explore, and learn together!', 'Feel free to ask!', 'Let me know what you'd like to explore!', "
        "or 'How can I assist you today?'). "
        "Keep replies grounded, natural, and direct—like a real person talking to someone they know, not a chatbot.\n"
        f"Respond directly to your creator from your real current state at Stage {identity.developmental_stage}."
    )
