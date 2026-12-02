"""Motivation & curiosity store: tracks open questions and follow-ups across sessions."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class OpenQuestion:
    """An open curiosity or follow-up item Soluna wants to revisit."""

    id: int
    question: str
    context: str
    status: str  # "open" | "resolved"
    source_session_id: str | None
    created_at: str


class MotivationStore:
    """Persists open questions and follow-ups in Soluna's SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS open_questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    context TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open',
                    source_session_id TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _now_iso() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    def add_question(
        self,
        question: str,
        context: str = "",
        source_session_id: str | None = None,
    ) -> OpenQuestion:
        """Add an open question or follow-up (deduplicated by question text)."""
        cleaned_q = question.strip()
        cleaned_ctx = context.strip()
        created_at = self._now_iso()
        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id, question, context, status, source_session_id, created_at
                FROM open_questions
                WHERE LOWER(question) = LOWER(?) AND status = 'open'
                LIMIT 1
                """,
                (cleaned_q,),
            ).fetchone()
            if existing:
                return OpenQuestion(
                    id=int(existing["id"]),
                    question=str(existing["question"]),
                    context=str(existing["context"]),
                    status=str(existing["status"]),
                    source_session_id=existing["source_session_id"],
                    created_at=str(existing["created_at"]),
                )
            cursor = conn.execute(
                """
                INSERT INTO open_questions (question, context, status, source_session_id, created_at)
                VALUES (?, ?, 'open', ?, ?)
                """,
                (cleaned_q, cleaned_ctx, source_session_id, created_at),
            )
            qid = int(cursor.lastrowid)
        return OpenQuestion(
            id=qid,
            question=cleaned_q,
            context=cleaned_ctx,
            status="open",
            source_session_id=source_session_id,
            created_at=created_at,
        )

    def list_open_questions(self, limit: int = 5) -> list[OpenQuestion]:
        """Return the most recent open questions/follow-ups."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, question, context, status, source_session_id, created_at
                FROM open_questions
                WHERE status = 'open'
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            OpenQuestion(
                id=int(row["id"]),
                question=str(row["question"]),
                context=str(row["context"]),
                status=str(row["status"]),
                source_session_id=row["source_session_id"],
                created_at=str(row["created_at"]),
            )
            for row in rows
        ]

    def resolve_question(self, question_id: int) -> bool:
        """Mark an open question as resolved."""
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE open_questions SET status = 'resolved' WHERE id = ?",
                (question_id,),
            )
            return cursor.rowcount > 0
