"""SQLite-backed conversation memory for WhatsApp users."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


DEFAULT_DB_PATH = Path("field_assistant.sqlite3")
MAX_STORED_TURNS_PER_USER = 20


class ConversationStore:
    """Persist short conversation history keyed by WhatsApp phone number.

    The design intentionally stores only recent turns. In humanitarian contexts,
    memory improves follow-up questions, but retaining too much user text can
    create privacy risk if phones, logs, or servers are compromised.
    """

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        """Create a store and ensure the messages table exists."""

        self.db_path = Path(db_path)
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self._create_schema()

    def add_turn(self, phone_number: str, role: str, content: str) -> None:
        """Persist one user or assistant turn and prune older records."""

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO messages (phone_number, role, content)
                VALUES (?, ?, ?)
                """,
                (phone_number, role, content),
            )
            self._prune_old_turns(phone_number)

    def get_recent_turns(self, phone_number: str, exchange_count: int = 5) -> list[dict[str, str]]:
        """Return the last N exchanges as role/content dictionaries.

        An exchange is counted as a user turn plus an assistant turn, so five
        exchanges means up to ten individual turns.
        """

        turn_limit = exchange_count * 2
        rows = self.connection.execute(
            """
            SELECT role, content
            FROM messages
            WHERE phone_number = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (phone_number, turn_limit),
        ).fetchall()

        return [
            {"role": row["role"], "content": row["content"]}
            for row in reversed(rows)
        ]

    def reset(self, phone_number: str) -> None:
        """Clear stored history for a user when they send a reset command."""

        with self.connection:
            self.connection.execute(
                "DELETE FROM messages WHERE phone_number = ?",
                (phone_number,),
            )

    def is_repeated_user_message(self, phone_number: str, content: str) -> bool:
        """Detect whether the newest user text matches the last user turn.

        Repeats are common when connectivity is poor or a sender is unsure
        whether WhatsApp delivered a message. Detecting them lets the assistant
        vary wording instead of sounding stuck.
        """

        row = self.connection.execute(
            """
            SELECT content
            FROM messages
            WHERE phone_number = ? AND role = 'user'
            ORDER BY id DESC
            LIMIT 1
            """,
            (phone_number,),
        ).fetchone()

        if row is None:
            return False

        return _normalize_for_repeat(row["content"]) == _normalize_for_repeat(content)

    def close(self) -> None:
        """Close the SQLite connection."""

        self.connection.close()

    def _create_schema(self) -> None:
        """Create tables and indexes used by the lightweight memory store."""

        with self.connection:
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone_number TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            self.connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_phone_created
                ON messages (phone_number, id)
                """
            )

    def _prune_old_turns(self, phone_number: str) -> None:
        """Remove turns beyond the retention window for one phone number."""

        self.connection.execute(
            """
            DELETE FROM messages
            WHERE phone_number = ?
              AND id NOT IN (
                SELECT id
                FROM messages
                WHERE phone_number = ?
                ORDER BY id DESC
                LIMIT ?
              )
            """,
            (phone_number, phone_number, MAX_STORED_TURNS_PER_USER),
        )


def _normalize_for_repeat(content: str) -> str:
    """Normalize message text before duplicate comparison."""

    return " ".join(content.strip().lower().split())


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite row to a plain dictionary for debugging or tests."""

    return dict(row)
