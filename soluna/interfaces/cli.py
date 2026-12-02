"""Minimal terminal chat interface with live inspection and backup commands."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from soluna import __stage__, __stage_label__, __version__
from soluna.cognition.core import CognitionCore
from soluna.config import SolunaConfig, load_config
from soluna.engine.base import EngineError
from soluna.engine.factory import create_adapter, create_tiered_adapters
from soluna.engine.ollama import ensure_ollama_running
from soluna.identity.store import IdentityStore
from soluna.memory.episodic import EpisodicMemoryStore
from soluna.personality.store import PersonalityStore


HELP_TEXT = """
Available commands:
  /identity        Show her current identity (data/identity.json)
  /name <name>     Permanently set her name in data/identity.json
  /personality     Show her current traits, preferences, and interests
  /facts           Show long-term structured facts stored in memory
  /memory          Show recorded turns from this session
  /history         Show stored summaries from previous sessions
  /prompt          Show the exact system prompt assembled for her right now
  /status          Show active session, engine, and database statistics
  /backup          Create a timestamped backup of the data/ folder
  /help            Show this help message
  /exit            Run post-session reflection and end the session
""".strip()


def create_data_backup(data_dir: Path, backups_dir: Path) -> Path:
    """Copy the entire data/ directory into a timestamped backup folder."""
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    destination = backups_dir / f"genesis_backup_{timestamp}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(data_dir, destination)
    return destination


def handle_command(command: str, core: CognitionCore, config: SolunaConfig) -> bool:
    """Handle slash commands. Returns False if the CLI should exit."""
    cmd = command.strip().lower()

    if cmd in ("/exit", "/quit"):
        return False

    if cmd == "/help":
        print(f"\n{HELP_TEXT}\n")
        return True

    if cmd == "/identity":
        formatted = json.dumps(core.identity.to_dict(), indent=2)
        print(f"\n--- Identity ({config.identity_path}) ---\n{formatted}\n")
        return True

    if cmd == "/memory":
        turns = core.session_turns()
        print(f"\n--- Session Memory ({core.session.session_id}) ---")
        if not turns:
            print("(No turns recorded in this session yet.)\n")
            return True
        for turn in turns:
            speaker = "You" if turn.role == "user" else core.identity.display_name
            print(f"[{turn.created_at}] {speaker}: {turn.content}")
        print()
        return True

    if cmd.startswith("/name "):
        new_name = command.strip()[6:].strip()
        if not new_name:
            print("\nUsage: /name <new_name>\n")
            return True
        updated = core.set_name(new_name)
        print(f"\nName permanently updated to: {updated.display_name}\n")
        return True

    if cmd == "/personality":
        if not core.personality:
            print("\n(Personality module not loaded.)\n")
            return True
        formatted = json.dumps(core.personality.to_dict(), indent=2)
        print(f"\n--- Personality ({config.personality_path}) ---\n{formatted}\n")
        return True

    if cmd == "/facts":
        facts = core.list_facts()
        print("\n--- Long-Term Structured Facts ---")
        if not facts:
            print("(No long-term facts stored yet.)\n")
            return True
        for fact in facts:
            print(f"#{fact.id} [{fact.category}] {fact.content}")
        print()
        return True

    if cmd == "/history":
        summaries = core.memory_store.get_recent_summaries(limit=10)
        print("\n--- Past Session Summaries ---")
        if not summaries:
            print("(No session summaries saved yet.)\n")
            return True
        for item in summaries:
            print(f"[{item.session_started_at} | {item.session_id}] {item.summary}")
        print()
        return True

    if cmd == "/prompt":
        print("\n--- Current System Prompt ---")
        print(core.current_system_prompt())
        print("--- End Prompt ---\n")
        return True

    if cmd == "/status":
        stats = core.memory_store.get_stats()
        print("\n--- Project Soluna Status ---")
        print(f"Version:         {__version__} (Stage {__stage__}: {__stage_label__})")
        print(f"Entity:          {core.identity.display_name} [{core.identity.entity_id}]")
        print(f"Session ID:      {core.session.session_id}")
        print(f"Engine:          {core.adapter.provider_name} / {core.adapter.model_name}")
        print(f"Total Sessions:  {stats['sessions']}")
        print(f"Total Messages:  {stats['messages']}")
        print(f"Saved Summaries: {stats['summaries']}")
        print(f"Last Spoke:      {core.elapsed_since_last_session()}")
        print(f"Data Folder:     {config.data_dir}")
        print()
        return True

    if cmd == "/backup":
        backup_path = create_data_backup(config.data_dir, config.backups_dir)
        print(f"\nBackup created at: {backup_path}\n")
        return True

    print(f"\nUnknown command: {command}. Type /help to see available commands.\n")
    return True


def save_gemini_env(project_root: Path, api_key: str, model: str = "gemini-3.8-flash") -> Path:
    """Write a clean .env configuration file for the Gemini engine."""
    env_path = project_root / ".env"
    content = (
        "# Project Soluna local configuration (keep this file private)\n"
        "SOLUNA_PROVIDER=gemini\n"
        f"SOLUNA_MODEL={model}\n"
        f"GEMINI_API_KEY={api_key.strip()}\n"
    )
    env_path.write_text(content, encoding="utf-8")
    return env_path


def prompt_first_time_setup(project_root: Path) -> bool:
    """Offer an interactive setup wizard to create .env when missing."""
    print("\nWelcome to Project Soluna — First-Time Setup")
    print("To give her a language engine, she needs a Google Gemini API key.")
    print("You can get a free key at: https://aistudio.google.com/apikey\n")

    try:
        key = input("Paste your Gemini API key here (or press Enter to exit): ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return False

    if not key:
        return False

    env_path = save_gemini_env(project_root, key)
    print(f"\nSaved your configuration to {env_path}\n")
    return True


def run_cli(project_root: Path | None = None) -> int:
    """Start the interactive terminal session for Project Soluna."""
    root = project_root or Path(__file__).resolve().parent.parent
    config = load_config(root)

    try:
        adapter, thinker_adapter, subconscious_adapter = create_tiered_adapters(config)
    except EngineError as exc:
        if config.provider == "gemini" and not config.gemini_api_key:
            if prompt_first_time_setup(config.project_root):
                config = load_config(config.project_root)
                try:
                    adapter, thinker_adapter, subconscious_adapter = create_tiered_adapters(config)
                except EngineError as retry_exc:
                    print(f"\n[Setup Error] {retry_exc}\n")
                    return 1
            else:
                print(
                    f"\nNo key entered. You can run 'python run.py' again anytime to set it up.\n"
                )
                return 1
        else:
            print("\n[Setup Needed] Could not start the language engine.")
            print(f"Reason: {exc}\n")
            return 1

    identity_store = IdentityStore(config.identity_path)
    personality_store = PersonalityStore(config.personality_path)
    memory_store = EpisodicMemoryStore(config.memory_db_path)
    if config.provider == "ollama":
        ensure_ollama_running(config.ollama_base_url)
    core = CognitionCore(
        identity_store=identity_store,
        memory_store=memory_store,
        adapter=adapter,
        thinker_adapter=thinker_adapter,
        subconscious_adapter=subconscious_adapter,
        personality_store=personality_store,
    )

    print("=" * 64)
    print(f"Project Soluna v{__version__} — Stage {__stage__}: {__stage_label__}")
    print(f"Entity:     {core.identity.display_name}")
    print(f"Engine:     {adapter.provider_name} ({adapter.model_name})")
    print(f"Session:    {core.session.session_id}")
    print(f"Last Spoke: {core.elapsed_since_last_session()}")
    print("Type /help for inspection commands, or /exit to save & end.")
    print("=" * 64)
    print()

    try:
        while True:
            try:
                user_input = input("You > ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not user_input:
                continue

            if user_input.startswith("/"):
                if not handle_command(user_input, core, config):
                    break
                continue

            try:
                response = core.respond(user_input, temperature=config.temperature)
                print(f"\n{core.identity.display_name} > {response.text}\n")
            except EngineError as exc:
                print(f"\n[Engine Error] {exc}\n")
    finally:
        if core.session_turns():
            print("Running post-session reflection (summary + facts + personality)...")
        reflection = core.reflect_and_close()
        if reflection.summary:
            print(f"Summary saved: {reflection.summary.summary}")
        if reflection.facts_added or reflection.interests_added or reflection.preferences_added:
            print(
                f"Learned: {reflection.facts_added} fact(s), "
                f"{reflection.interests_added} interest(s), "
                f"{reflection.preferences_added} preference(s)."
            )
        print(f"Session {core.session.session_id} saved to {config.memory_db_path}.")

    return 0
