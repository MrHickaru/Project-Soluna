"""Builds model-independent system instructions from real persistent state."""

from __future__ import annotations

from datetime import datetime

from genesis.identity.store import Identity
from genesis.memory.episodic import ConversationTurn, SemanticFact, SessionSummary
from genesis.personality.store import Personality


IMPLEMENTED_CAPABILITIES = (
    "Text-based conversation through a local terminal or desktop GUI.",
    "Awareness of the current local date, time, and how long ago you last spoke with your creator.",
    "Reading your foundational identity and persistent personality traits/preferences/interests from disk.",
    "Recording every turn of the active conversation session into your local database.",
    "Recalling summaries of past sessions and structured long-term facts learned across conversations.",
    "Post-session reflection that extracts factual memories, emerging interests, and communication preferences.",
)

UNIMPLEMENTED_CAPABILITIES = (
    "Voice hearing or speech (planned for Phase 4).",
    "Seeing the computer screen, browsing files, or taking actions on the computer (planned for Phase 5).",
    "Autonomous background goals, self-initiated conversations, or modifying your own code (planned for Phase 6).",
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
        f"Respond directly to your creator from your real current state at Stage {identity.developmental_stage}."
    )
