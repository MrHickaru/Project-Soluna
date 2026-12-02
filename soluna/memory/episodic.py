"""SQLite-backed episodic memory store for sessions and conversation turns."""

from __future__ import annotations

import re
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class SessionRecord:
    """Metadata for a single conversation session."""

    session_id: str
    started_at: str
    ended_at: str | None
    stage: str
    provider: str
    model: str


@dataclass(frozen=True)
class ConversationTurn:
    """A single recorded message within a conversation session."""

    id: int
    session_id: str
    role: str
    content: str
    created_at: str
    model_used: str | None = None


@dataclass(frozen=True)
class SessionSummary:
    """Stored summary of a completed conversation session."""

    session_id: str
    summary: str
    created_at: str
    session_started_at: str
    session_ended_at: str | None = None


@dataclass(frozen=True)
class SemanticFact:
    """A structured long-term fact learned from interactions."""

    id: int
    category: str  # "creator", "self", "shared_topic", "preference"
    content: str
    source_session_id: str | None
    created_at: str


@dataclass(frozen=True)
class Perspective:
    """A tentative opinion or conclusion formed and revisited over time."""

    id: int
    topic: str
    view: str
    confidence: float
    source_session_id: str | None
    updated_at: str


@dataclass(frozen=True)
class FeedbackRecord:
    """Explicit creator feedback or correction recorded for behavioral learning."""

    id: int
    category: str  # "style", "accuracy", "behavior", "general"
    note: str
    source_session_id: str | None
    created_at: str


class EpisodicMemoryStore:
    """Persists conversation sessions and turns in a local SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    stage TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    model_used TEXT,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session_id
                    ON messages(session_id, id);

                CREATE TABLE IF NOT EXISTS session_summaries (
                    session_id TEXT PRIMARY KEY,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS semantic_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_session_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (source_session_id) REFERENCES sessions(session_id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_semantic_memory_category
                    ON semantic_memory(category, id);

                CREATE TABLE IF NOT EXISTS perspectives (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL UNIQUE,
                    view TEXT NOT NULL,
                    confidence REAL NOT NULL DEFAULT 0.5,
                    source_session_id TEXT,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (source_session_id) REFERENCES sessions(session_id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    note TEXT NOT NULL,
                    source_session_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (source_session_id) REFERENCES sessions(session_id) ON DELETE SET NULL
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                    content,
                    content='messages',
                    content_rowid='id'
                );

                CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
                    INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
                END;

                CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
                    INSERT INTO messages_fts(messages_fts, rowid, content) VALUES('delete', old.id, old.content);
                END;
                """
            )
            # Backfill FTS5 index if messages exist that aren't indexed yet.
            msg_count = int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])
            fts_count = int(conn.execute("SELECT COUNT(*) FROM messages_fts").fetchone()[0])
            if msg_count > 0 and fts_count == 0:
                conn.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild');")

    @staticmethod
    def now_iso() -> str:
        """Return the current local timestamp in ISO-8601 format."""
        return datetime.now().astimezone().isoformat(timespec="seconds")

    def start_session(self, stage: str, provider: str, model: str) -> SessionRecord:
        """Create and persist a new conversation session."""
        session = SessionRecord(
            session_id=uuid.uuid4().hex[:12],
            started_at=self.now_iso(),
            ended_at=None,
            stage=stage,
            provider=provider,
            model=model,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (session_id, started_at, ended_at, stage, provider, model)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session.session_id,
                    session.started_at,
                    session.ended_at,
                    session.stage,
                    session.provider,
                    session.model,
                ),
            )
        return session

    def end_session(self, session_id: str) -> None:
        """Mark an active session as ended."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET ended_at = ? WHERE session_id = ?",
                (self.now_iso(), session_id),
            )

    def add_turn(
        self,
        session_id: str,
        role: str,
        content: str,
        model_used: str | None = None,
    ) -> ConversationTurn:
        """Record a conversation turn and return the saved record."""
        created_at = self.now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO messages (session_id, role, content, created_at, model_used)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, role, content, created_at, model_used),
            )
            turn_id = int(cursor.lastrowid)
        return ConversationTurn(
            id=turn_id,
            session_id=session_id,
            role=role,
            content=content,
            created_at=created_at,
            model_used=model_used,
        )

    def get_session_turns(self, session_id: str, limit: int | None = None) -> list[ConversationTurn]:
        """Fetch turns for a session in chronological order."""
        with self._connect() as conn:
            if limit is not None:
                rows = conn.execute(
                    """
                    SELECT id, session_id, role, content, created_at, model_used
                    FROM (
                        SELECT id, session_id, role, content, created_at, model_used
                        FROM messages
                        WHERE session_id = ?
                        ORDER BY id DESC
                        LIMIT ?
                    )
                    ORDER BY id ASC
                    """,
                    (session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, session_id, role, content, created_at, model_used
                    FROM messages
                    WHERE session_id = ?
                    ORDER BY id ASC
                    """,
                    (session_id,),
                ).fetchall()

        return [
            ConversationTurn(
                id=int(row["id"]),
                session_id=str(row["session_id"]),
                role=str(row["role"]),
                content=str(row["content"]),
                created_at=str(row["created_at"]),
                model_used=row["model_used"],
            )
            for row in rows
        ]

    def get_stats(self) -> dict[str, int]:
        """Return total counts of recorded sessions, messages, and summaries."""
        with self._connect() as conn:
            session_count = int(conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])
            message_count = int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])
            summary_count = int(
                conn.execute("SELECT COUNT(*) FROM session_summaries").fetchone()[0]
            )
            fact_count = int(
                conn.execute("SELECT COUNT(*) FROM semantic_memory").fetchone()[0]
            )
        return {
            "sessions": session_count,
            "messages": message_count,
            "summaries": summary_count,
            "facts": fact_count,
        }

    def save_session_summary(self, session_id: str, summary: str) -> SessionSummary:
        """Save or update a concise summary for a session."""
        cleaned = summary.strip()
        if not cleaned:
            raise ValueError("Session summary cannot be empty.")

        created_at = self.now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO session_summaries (session_id, summary, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    summary = excluded.summary,
                    created_at = excluded.created_at
                """,
                (session_id, cleaned, created_at),
            )
            row = conn.execute(
                "SELECT started_at, ended_at FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()

        return SessionSummary(
            session_id=session_id,
            summary=cleaned,
            created_at=created_at,
            session_started_at=str(row["started_at"]) if row else created_at,
            session_ended_at=row["ended_at"] if row else None,
        )

    def get_recent_summaries(
        self,
        limit: int = 5,
        exclude_session_id: str | None = None,
    ) -> list[SessionSummary]:
        """Return recent session summaries in chronological order."""
        with self._connect() as conn:
            if exclude_session_id:
                rows = conn.execute(
                    """
                    SELECT session_id, summary, created_at, started_at, ended_at
                    FROM (
                        SELECT ss.session_id, ss.summary, ss.created_at, s.started_at, s.ended_at
                        FROM session_summaries ss
                        JOIN sessions s ON s.session_id = ss.session_id
                        WHERE ss.session_id != ?
                        ORDER BY s.started_at DESC
                        LIMIT ?
                    )
                    ORDER BY started_at ASC
                    """,
                    (exclude_session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT session_id, summary, created_at, started_at, ended_at
                    FROM (
                        SELECT ss.session_id, ss.summary, ss.created_at, s.started_at, s.ended_at
                        FROM session_summaries ss
                        JOIN sessions s ON s.session_id = ss.session_id
                        ORDER BY s.started_at DESC
                        LIMIT ?
                    )
                    ORDER BY started_at ASC
                    """,
                    (limit,),
                ).fetchall()

        return [
            SessionSummary(
                session_id=str(row["session_id"]),
                summary=str(row["summary"]),
                created_at=str(row["created_at"]),
                session_started_at=str(row["started_at"]),
                session_ended_at=row["ended_at"],
            )
            for row in rows
        ]

    def get_last_prior_session(
        self,
        exclude_session_id: str | None = None,
    ) -> SessionRecord | None:
        """Return the most recent prior session that actually had at least one message."""
        with self._connect() as conn:
            if exclude_session_id:
                row = conn.execute(
                    """
                    SELECT s.session_id, s.started_at, s.ended_at, s.stage, s.provider, s.model
                    FROM sessions s
                    WHERE s.session_id != ?
                      AND EXISTS (SELECT 1 FROM messages m WHERE m.session_id = s.session_id)
                    ORDER BY s.started_at DESC
                    LIMIT 1
                    """,
                    (exclude_session_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT s.session_id, s.started_at, s.ended_at, s.stage, s.provider, s.model
                    FROM sessions s
                    WHERE EXISTS (SELECT 1 FROM messages m WHERE m.session_id = s.session_id)
                    ORDER BY s.started_at DESC
                    LIMIT 1
                    """
                ).fetchone()

        if not row:
            return None

        return SessionRecord(
            session_id=str(row["session_id"]),
            started_at=str(row["started_at"]),
            ended_at=row["ended_at"],
            stage=str(row["stage"]),
            provider=str(row["provider"]),
            model=str(row["model"]),
        )

    def has_summary(self, session_id: str) -> bool:
        """Check whether a summary already exists for the given session."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM session_summaries WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return row is not None

    def add_fact(
        self,
        category: str,
        content: str,
        source_session_id: str | None = None,
    ) -> SemanticFact:
        """Store a long-term fact, avoiding case-insensitive duplicates."""
        cleaned_cat = category.strip().lower() or "shared_topic"
        cleaned_content = content.strip()
        if not cleaned_content:
            raise ValueError("Fact content cannot be empty.")

        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id, category, content, source_session_id, created_at
                FROM semantic_memory
                WHERE LOWER(content) = LOWER(?)
                LIMIT 1
                """,
                (cleaned_content,),
            ).fetchone()
            if existing:
                return SemanticFact(
                    id=int(existing["id"]),
                    category=str(existing["category"]),
                    content=str(existing["content"]),
                    source_session_id=existing["source_session_id"],
                    created_at=str(existing["created_at"]),
                )

            created_at = self.now_iso()
            cursor = conn.execute(
                """
                INSERT INTO semantic_memory (category, content, source_session_id, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (cleaned_cat, cleaned_content, source_session_id, created_at),
            )
            fact_id = int(cursor.lastrowid)

        return SemanticFact(
            id=fact_id,
            category=cleaned_cat,
            content=cleaned_content,
            source_session_id=source_session_id,
            created_at=created_at,
        )

    def list_facts(self, limit: int = 50) -> list[SemanticFact]:
        """Return stored long-term semantic facts."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, category, content, source_session_id, created_at
                FROM semantic_memory
                ORDER BY id ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            SemanticFact(
                id=int(row["id"]),
                category=str(row["category"]),
                content=str(row["content"]),
                source_session_id=row["source_session_id"],
                created_at=str(row["created_at"]),
            )
            for row in rows
        ]

    def delete_fact(self, fact_id: int) -> bool:
        """Delete a stored fact by ID. Returns True if a row was removed."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM semantic_memory WHERE id = ?", (fact_id,))
            return cursor.rowcount > 0

    def search_past_turns(
        self,
        query: str,
        exclude_session_id: str | None = None,
        limit: int = 5,
    ) -> list[ConversationTurn]:
        """Full-text search (FTS5) over past conversation turns for relevant recall."""
        tokens = [
            tok.lower()
            for tok in re.findall(r"[A-Za-z0-9]+", query)
            if len(tok) >= 3
        ]
        # Deduplicate while preserving order, cap at 8 keywords for a clean FTS5 query.
        unique_tokens = list(dict.fromkeys(tokens))[:8]
        if not unique_tokens:
            return []

        fts_query = " OR ".join(unique_tokens)
        with self._connect() as conn:
            if exclude_session_id:
                rows = conn.execute(
                    """
                    SELECT m.id, m.session_id, m.role, m.content, m.created_at, m.model_used
                    FROM messages_fts f
                    JOIN messages m ON m.id = f.rowid
                    WHERE messages_fts MATCH ? AND m.session_id != ?
                    ORDER BY bm25(messages_fts), m.id DESC
                    LIMIT ?
                    """,
                    (fts_query, exclude_session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT m.id, m.session_id, m.role, m.content, m.created_at, m.model_used
                    FROM messages_fts f
                    JOIN messages m ON m.id = f.rowid
                    WHERE messages_fts MATCH ?
                    ORDER BY bm25(messages_fts), m.id DESC
                    LIMIT ?
                    """,
                    (fts_query, limit),
                ).fetchall()

        return [
            ConversationTurn(
                id=int(row["id"]),
                session_id=str(row["session_id"]),
                role=str(row["role"]),
                content=str(row["content"]),
                created_at=str(row["created_at"]),
                model_used=row["model_used"],
            )
            for row in rows
        ]

    def upsert_perspective(
        self,
        topic: str,
        view: str,
        confidence: float = 0.5,
        source_session_id: str | None = None,
    ) -> Perspective:
        """Create or update a tentative perspective on a topic."""
        cleaned_topic = topic.strip()
        cleaned_view = view.strip()
        clamped_conf = max(0.0, min(1.0, float(confidence)))
        updated_at = self.now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO perspectives (topic, view, confidence, source_session_id, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(topic) DO UPDATE SET
                    view = excluded.view,
                    confidence = excluded.confidence,
                    source_session_id = excluded.source_session_id,
                    updated_at = excluded.updated_at
                """,
                (cleaned_topic, cleaned_view, clamped_conf, source_session_id, updated_at),
            )
            row = conn.execute(
                """
                SELECT id, topic, view, confidence, source_session_id, updated_at
                FROM perspectives
                WHERE topic = ?
                """,
                (cleaned_topic,),
            ).fetchone()

        return Perspective(
            id=int(row["id"]),
            topic=str(row["topic"]),
            view=str(row["view"]),
            confidence=float(row["confidence"]),
            source_session_id=row["source_session_id"],
            updated_at=str(row["updated_at"]),
        )

    def list_perspectives(self, limit: int = 20) -> list[Perspective]:
        """Return stored tentative perspectives ordered by most recently updated."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, topic, view, confidence, source_session_id, updated_at
                FROM perspectives
                ORDER BY updated_at DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            Perspective(
                id=int(row["id"]),
                topic=str(row["topic"]),
                view=str(row["view"]),
                confidence=float(row["confidence"]),
                source_session_id=row["source_session_id"],
                updated_at=str(row["updated_at"]),
            )
            for row in rows
        ]

    def add_feedback(
        self,
        category: str,
        note: str,
        source_session_id: str | None = None,
    ) -> FeedbackRecord:
        """Record explicit creator feedback (deduplicated by note)."""
        cleaned_cat = category.strip().lower() or "general"
        cleaned_note = note.strip()
        created_at = self.now_iso()
        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id, category, note, source_session_id, created_at
                FROM feedback
                WHERE LOWER(note) = LOWER(?)
                LIMIT 1
                """,
                (cleaned_note,),
            ).fetchone()
            if existing:
                return FeedbackRecord(
                    id=int(existing["id"]),
                    category=str(existing["category"]),
                    note=str(existing["note"]),
                    source_session_id=existing["source_session_id"],
                    created_at=str(existing["created_at"]),
                )
            cursor = conn.execute(
                """
                INSERT INTO feedback (category, note, source_session_id, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (cleaned_cat, cleaned_note, source_session_id, created_at),
            )
            fb_id = int(cursor.lastrowid)
        return FeedbackRecord(
            id=fb_id,
            category=cleaned_cat,
            note=cleaned_note,
            source_session_id=source_session_id,
            created_at=created_at,
        )

    def list_feedback(self, limit: int = 20) -> list[FeedbackRecord]:
        """Return recorded creator feedback items."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, category, note, source_session_id, created_at
                FROM feedback
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            FeedbackRecord(
                id=int(row["id"]),
                category=str(row["category"]),
                note=str(row["note"]),
                source_session_id=row["source_session_id"],
                created_at=str(row["created_at"]),
            )
            for row in rows
        ]
