# Project Soluna — Developmental Roadmap

This is a living plan. We move to the next milestone only after testing the current one and giving you time to interact with her at each stage.

---

## Phase 1 — The Beginning (Foundation & Continuity)

### Milestone 0.1 — "Her First Breath"
- [x] Establish permanent project directory and backup strategy
- [x] Create `identity.json` (unnamed, Stage `0.1`, creator relationship, foundational rules)
- [x] Build SQLite episodic logger (`sessions` and `messages` tables)
- [x] Build model-independent Engine Adapter (`gemini`, `openai_compat`, `ollama`)
- [x] Build Cognition loop with real time awareness and honest capability boundaries
- [x] Build terminal CLI with `/identity`, `/memory`, `/prompt`, `/status`, `/backup`
- [x] Automated unit & integration tests (using mock model adapter)

### Milestone 0.2 — "Continuity Across Sleep"
- [x] Load recent session summaries / recent turns on startup so closing the terminal no longer resets her awareness
- [x] Track elapsed time since your last conversation ("It has been 2 days since we last spoke")
- [x] Add an end-of-session summary writer stored in SQLite (`session_summaries` table)
- [x] Add `/history` command to inspect saved session summaries

### Milestone 0.2.5 — "Clickable Desktop GUI"
- [x] Build a clean, local clickable desktop interface (using Python's built-in `tkinter`, zero extra dependencies) on top of the exact same `CognitionCore`

---

## Phase 2 — Identity & Personality (Emergence Over Scripting)

### Milestone 0.3 — "Naming & First Traits"
- [x] Introduce `soluna/personality/` with inspectable, versioned `personality.json`
- [x] Allow decisions made together (such as her name) to be committed permanently with confirmation
- [x] Track communication tendencies and preferences as structured, adjustable weights rather than static prose

---

## Phase 3 — Memory & Learning (Real State Evolution)

### Milestone 0.4 — "Long-Term Fact Memory & Reflection"
- [x] Add `semantic_memory` table in SQLite for facts about you, herself, and shared subjects
- [x] Implement post-session reflection that extracts concrete facts and updates memory with provenance (when learned, source session)
- [x] Add memory inspection, editing, and deletion commands so you maintain full control

### Milestone 0.5 — "Smart Recall, Dual-Mode Thinking & Perspectives" *(Current)*
- [x] Add SQLite FTS5 full-text search to automatically recall relevant past exchanges on each turn
- [x] Add zero-swap dual-mode local thinking (`think=false` for fast chat, `think=true` for deep reasoning & reflection on `qwen3:8b`)
- [x] Record explicit creator feedback and recurring patterns (`feedback` table)
- [x] Add structured reflection prompts that let her form and store tentative perspectives (`perspectives` table) and revisit them over time

---

## Phase 4 — Digital Environment Awareness & Supervised Agency *(Next)*
- [ ] Read-only observation: active window awareness, explicitly shared files/folders
- [ ] Screen understanding with explicit capture consent
- [ ] Permission-gated actions with confirmation prompts, dry-run previews, and rollback logs

---

## Phase 6 — Long-Term Evolution
- [ ] Motivation & curiosity module (internal goals and self-initiated check-ins)
- [ ] Functional emotional/affective state model influencing attention and priorities
- [ ] Sandbox-tested architectural self-improvement proposals (requiring creator approval)
