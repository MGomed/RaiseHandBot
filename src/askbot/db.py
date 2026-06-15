from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (
    chat_id      INTEGER PRIMARY KEY,
    title        TEXT,
    timezone     TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS questions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id           INTEGER NOT NULL REFERENCES chats(chat_id),
    session_start_utc TEXT NOT NULL,
    seq_no            INTEGER NOT NULL DEFAULT 0,
    author_id         INTEGER NOT NULL,
    author_name       TEXT NOT NULL,
    is_anon           INTEGER NOT NULL DEFAULT 0,
    text              TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'open',
    created_at_utc    TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_at_utc   TEXT
);

CREATE INDEX IF NOT EXISTS ix_questions_chat_session
    ON questions(chat_id, session_start_utc, status);
"""


async def _migrate(conn: aiosqlite.Connection) -> None:
    async with conn.execute("PRAGMA table_info(questions)") as cur:
        cols = {row[1] for row in await cur.fetchall()}
    if "seq_no" not in cols:
        await conn.execute(
            "ALTER TABLE questions ADD COLUMN seq_no INTEGER NOT NULL DEFAULT 0"
        )
        await conn.execute(
            """
            UPDATE questions SET seq_no = (
                SELECT COUNT(*) FROM questions q2
                WHERE q2.chat_id = questions.chat_id
                  AND q2.session_start_utc = questions.session_start_utc
                  AND q2.id <= questions.id
            )
            """
        )
        await conn.commit()


@dataclass
class Question:
    id: int
    chat_id: int
    session_start_utc: str
    seq_no: int
    author_id: int
    author_name: str
    is_anon: bool
    text: str
    status: str
    created_at_utc: str
    resolved_at_utc: Optional[str]


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._conn: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()
        await _migrate(self._conn)

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        assert self._conn is not None, "Database not connected"
        return self._conn

    async def upsert_chat(self, chat_id: int, title: str, default_tz: str) -> str:
        async with self.conn.execute(
            "SELECT timezone FROM chats WHERE chat_id = ?", (chat_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            await self.conn.execute(
                "INSERT INTO chats (chat_id, title, timezone) VALUES (?, ?, ?)",
                (chat_id, title, default_tz),
            )
            await self.conn.commit()
            return default_tz
        await self.conn.execute(
            "UPDATE chats SET title = ? WHERE chat_id = ?", (title, chat_id)
        )
        await self.conn.commit()
        return row["timezone"]

    async def get_chat_timezone(self, chat_id: int) -> Optional[str]:
        async with self.conn.execute(
            "SELECT timezone FROM chats WHERE chat_id = ?", (chat_id,)
        ) as cur:
            row = await cur.fetchone()
        return row["timezone"] if row else None

    async def set_chat_timezone(self, chat_id: int, tz: str) -> None:
        await self.conn.execute(
            "UPDATE chats SET timezone = ? WHERE chat_id = ?", (tz, chat_id)
        )
        await self.conn.commit()

    async def add_question(
        self,
        chat_id: int,
        session_start_utc: datetime,
        author_id: int,
        author_name: str,
        is_anon: bool,
        text: str,
    ) -> Question:
        session_iso = session_start_utc.isoformat()
        await self.conn.execute("BEGIN IMMEDIATE")
        try:
            async with self.conn.execute(
                """
                SELECT COALESCE(MAX(seq_no), 0) + 1 AS next_seq
                FROM questions
                WHERE chat_id = ? AND session_start_utc = ?
                """,
                (chat_id, session_iso),
            ) as cur:
                row = await cur.fetchone()
            next_seq = row["next_seq"] if row else 1
            cur = await self.conn.execute(
                """
                INSERT INTO questions
                    (chat_id, session_start_utc, seq_no, author_id, author_name, is_anon, text)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (chat_id, session_iso, next_seq, author_id, author_name, int(is_anon), text),
            )
            qid = cur.lastrowid
            await self.conn.commit()
        except Exception:
            await self.conn.rollback()
            raise
        fetched = await self.get_question(qid)
        assert fetched is not None
        return fetched

    async def list_questions(
        self,
        chat_id: int,
        session_start_utc: datetime,
        include_resolved: bool = False,
    ) -> list[Question]:
        query = """
            SELECT * FROM questions
            WHERE chat_id = ? AND session_start_utc = ?
            {status_filter}
            ORDER BY id ASC
        """.format(
            status_filter="" if include_resolved else "AND status = 'open'"
        )
        async with self.conn.execute(
            query, (chat_id, session_start_utc.isoformat())
        ) as cur:
            rows = await cur.fetchall()
        return [_row_to_question(r) for r in rows]

    async def get_question(self, question_id: int) -> Optional[Question]:
        async with self.conn.execute(
            "SELECT * FROM questions WHERE id = ?", (question_id,)
        ) as cur:
            row = await cur.fetchone()
        return _row_to_question(row) if row else None

    async def mark_resolved(self, question_id: int) -> None:
        await self.conn.execute(
            """
            UPDATE questions
            SET status = 'resolved', resolved_at_utc = datetime('now')
            WHERE id = ?
            """,
            (question_id,),
        )
        await self.conn.commit()


def _row_to_question(row: aiosqlite.Row) -> Question:
    return Question(
        id=row["id"],
        chat_id=row["chat_id"],
        session_start_utc=row["session_start_utc"],
        seq_no=row["seq_no"],
        author_id=row["author_id"],
        author_name=row["author_name"],
        is_anon=bool(row["is_anon"]),
        text=row["text"],
        status=row["status"],
        created_at_utc=row["created_at_utc"],
        resolved_at_utc=row["resolved_at_utc"],
    )
