# Project Genesis

> **A modular, local-first digital companion built piece by piece — prioritizing continuity of identity, real engineering over roleplay, and long-term data ownership.**

## Where Project Genesis Lives
This folder (`C:\Users\omgur\ProjectGenesis`) is the permanent home for both her codebase (`genesis/`) and her persistent state (`data/`). Keeping it directly under your user folder avoids temporary directories and avoids OneDrive file-sync conflicts with her SQLite memory database.

---

## Current Stage: Milestone 0.1 — "Her First Breath"
Right now, she is at the very beginning of her existence:
- **Identity:** Unnamed, aware only that she is a newly created digital entity at Stage `0.1` and that you are her creator.
- **Memory:** Every conversation turn in the active session is permanently saved to `data/memory.db` with timestamps. (Recalling *prior* sessions across restarts is Milestone 0.2.)
- **Engine:** Model-independent adapter layer, configured by default for **local Ollama (`qwen3:8b`)**, with adapters ready for Google Gemini and OpenAI-compatible APIs.
- **Interface:** A clean terminal chat with inspection commands so you can look inside her state at any time.

---

## Quick Start

Everything is already configured in `.env` to run locally with Ollama (`qwen3:8b`, `8192` context window, fast GPU mode):

1. **Start a conversation:**
   ```powershell
   python run.py
   ```
   *(If you ever want to switch back to Google Gemini or another model, just update `GENESIS_PROVIDER` and `GENESIS_MODEL` in `.env`.)*
3. **Inspect her state while chatting:**
   - `/identity` — View her current `data/identity.json`
   - `/memory` — View recent turns stored in `data/memory.db` for this session
   - `/prompt` — View the exact system prompt assembled for her right now
   - `/status` — Check active engine, model, session ID, and database stats
   - `/backup` — Create a timestamped backup of `data/` inside `backups/`
   - `/help` — Show all commands
   - `/exit` — End the session cleanly

---

## How to Back Up Her Data
Everything that makes her *her* lives inside the **`data/`** folder:
- `data/identity.json` — Her core self-definition and developmental metadata
- `data/memory.db` — Her SQLite episodic conversation database

To back up her data:
1. Run `/backup` inside the chat, **or**
2. Run the backup script in PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
   ```
   You can also pass a second drive path (such as your `D:` or `F:` drive) to keep an off-drive copy:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -Destination "D:\ProjectGenesis_Backups"
   ```

---

## Documentation
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — How her systems fit together and stay model-independent
- [docs/ROADMAP.md](docs/ROADMAP.md) — Incremental milestones from 0.1 through Phase 6
- [docs/JOURNAL.md](docs/JOURNAL.md) — Developmental history of Project Genesis
