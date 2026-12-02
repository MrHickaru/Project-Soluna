# Project Soluna

> **A modular, local-first digital companion built piece by piece — prioritizing continuity of identity, real engineering over roleplay, and long-term data ownership.**

## Where Project Soluna Lives
This folder (`C:\Users\omgur\ProjectSoluna`) is the permanent home for both her codebase (`soluna/`) and her persistent state (`data/`). Keeping it directly under your user folder avoids temporary directories and avoids OneDrive file-sync conflicts with her SQLite memory database.

---

## Current Stage: Milestone 0.4 — "Structured Memory & Personality" (`v0.4.0`)
- **Identity & Personality:** Persistent, inspectable self-definition in `data/identity.json` (including permanent naming via `/name`) and evolving traits, preferences, and interests in `data/personality.json`.
- **Memory & Continuity:** Every conversation turn is saved to `data/memory.db` with timestamps. She retains awareness across sessions via session summaries, tracks elapsed time since your last conversation, and extracts long-term structured facts during post-session reflection.
- **Engine:** Model-independent adapter layer, configured by default for **local Ollama (`qwen3:8b`)**, with adapters ready for Google Gemini and OpenAI-compatible APIs.
- **Interfaces:** Both a clickable local desktop GUI (`Launch_Soluna.bat` / `run_gui.py`) and a terminal chat (`run.py`) with live state inspection commands.

---

## Quick Start

Everything is already configured in `.env` to run locally with Ollama (`qwen3:8b`, `8192` context window, fast GPU mode):

1. **Launch the Desktop GUI:**
   Double-click `Launch_Soluna.bat`, or run:
   ```powershell
   python run_gui.py
   ```
2. **Or start the Terminal CLI:**
   ```powershell
   python run.py
   ```
   *(If you ever want to switch back to Google Gemini or another model, just update `SOLUNA_PROVIDER` and `SOLUNA_MODEL` in `.env`.)*
3. **Inspect her state while chatting (CLI commands):**
   - `/identity` — View her current `data/identity.json`
   - `/name <name>` — Permanently set her name in `data/identity.json`
   - `/personality` — View her current traits, preferences, and interests (`data/personality.json`)
   - `/facts` — View long-term structured facts stored in memory
   - `/memory` — View recent turns stored in `data/memory.db` for this session
   - `/history` — View stored summaries from previous sessions
   - `/prompt` — View the exact system prompt assembled for her right now
   - `/status` — Check active engine, model, session ID, and database stats
   - `/backup` — Create a timestamped backup of `data/` inside `backups/`
   - `/help` — Show all commands
   - `/exit` — Run post-session reflection and end the session cleanly

---

## How to Back Up Her Data
Everything that makes her *her* lives inside the **`data/`** folder:
- `data/identity.json` — Her core self-definition and developmental metadata
- `data/personality.json` — Her traits, communication tendencies, preferences, and interests
- `data/memory.db` — Her SQLite episodic, summary, and long-term fact database

To back up her data:
1. Run `/backup` inside the chat, **or**
2. Run the backup script in PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
   ```
   You can also pass a second drive path (such as your `D:` or `F:` drive) to keep an off-drive copy:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -Destination "D:\ProjectSoluna_Backups"
   ```

---

## Documentation
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — How her systems fit together and stay model-independent
- [docs/ROADMAP.md](docs/ROADMAP.md) — Incremental milestones from 0.1 through Phase 6
- [docs/JOURNAL.md](docs/JOURNAL.md) — Developmental history of Project Soluna
