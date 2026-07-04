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

