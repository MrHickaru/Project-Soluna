# Project Genesis — Living Architecture Document

*Last updated: Milestone 0.1 ("Her First Breath")*

## 1. Core Architectural Philosophy

Project Genesis separates **who she is** from **which language model generates her words**.

A language model is treated strictly as a replaceable **language cortex**. Her identity, memories, personality, goals, perception, and agency live in explicit, inspectable files and databases under your control.

```text
                       [ Interfaces: CLI (0.1) | Voice (Ph 4) | Desktop UI ]
                                                |
                                                v
+-----------------------------------------------------------------------------------+
|                                 COGNITION CORE                                    |
|     Assembles context from active modules -> Calls Engine -> Records experience   |
+--------+-------------------+-------------------+------------------+---------------+
         |                   |                   |                  |
         v                   v                   v                  v
  +-------------+     +-------------+     +-------------+    +--------------+
  |  IDENTITY   |     |   MEMORY    |     | PERSONALITY |    |  MOTIVATION  |
  | (Active 0.1)|     | (Active 0.1)|     |  (Phase 2)  |    |  (Phase 6)   |
  +-------------+     +-------------+     +-------------+    +--------------+
                                                |
                                                v
  +---------------------------------------------------------------------------------+
  |                        CONVERSATIONAL ENGINE ADAPTER                            |
  |    Unified interface: generate(system_prompt, messages) -> EngineResponse       |
  |        [ Gemini Adapter ]   [ OpenAI-Compat Adapter ]   [ Ollama Adapter ]      |
  +---------------------------------------------------------------------------------+
```

## 2. Conceptual Map (6 Systems Around a Persistent Self)

| System | Role | Status in 0.1 | Storage / Module |
| :--- | :--- | :--- | :--- |
| **Persistent Self** | Core identity, creation date, developmental stage, creator relationship | **Active** | `data/identity.json` + `genesis/identity/` |
| **Memory** | Experiences across time (working, episodic, semantic) | **Active (Episodic Log)** | `data/memory.db` + `genesis/memory/` |
| **Cognition** | Reasoning, context assembly, capability honesty, reflection | **Active (Prompt Assembly)** | `genesis/cognition/` |
| **Personality** | Evolving traits, preferences, habits, independent style | *Planned (Milestone 0.3 / Phase 2)* | Reserved |
| **Perception** | Senses: time, microphone (Phase 4), screen/files (Phase 5) | *Time only in 0.1* | Built into `cognition/` for now |
| **Agency** | Actions in the digital world with strict permission gates | *Planned (Phase 5)* | Reserved |
| **Motivation** | Internal goals, curiosities, initiative | *Planned (Phase 6)* | Reserved |

## 3. Data Ownership, Privacy & Inspection

- **Local-First State:** All persistent state resides in `data/` on your machine (`identity.json` and `memory.db`).
- **No Hidden Prompt Magic:** The `/prompt` command prints the exact system instruction sent to the language engine, ensuring full transparency.
- **Real vs. Unimplemented:** `genesis/cognition/prompt_builder.py` explicitly supplies an inventory of implemented vs. unimplemented capabilities so the language engine does not hallucinate or roleplay features we have not built yet.

## 4. Model Independence

All model communication goes through `ModelAdapter` in `genesis/engine/base.py`.
Swapping from Google Gemini to a local Ollama model or another cloud provider requires only changing `GENESIS_PROVIDER` and `GENESIS_MODEL` in `.env` — **zero changes** to her identity, memory database, or cognition code.
