
"""
Initialise a SQLite database
Create a messages table
save user and assistant messages
retrieve messages for a givn session_id, in chronological order
"""
from pathlib import Path
import sqlite3
from typing import List, Tuple
import logging
from pi_controller.core.constants import CREATE_INDICES_QUERY, CREATE_MESSAGES_TABLE_QUERY, WRITE_AHEAD_LOGGING_CONFIG_QUERY
from datetime import datetime, timezone
from contextlib import closing

from shared.contracts import ChatMessageRole, ChatMessageSchema
from shared.paths import resolve_project_path
logger = logging.getLogger(__name__)
class ConversationStore:
    
    def __init__(self, db_path: str | Path = "conversation_store.db", connection_timeout: float = 5.0):
        self.db_path = str(resolve_project_path(db_path))
        Path(self.db_path).parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        self.connection_timeout = connection_timeout
        self._initialize_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.connection_timeout
        )
        conn.row_factory = sqlite3.Row
        return conn
    
    def _initialize_db(self):
        with closing(self._connect()) as conn:
            # Configure write-ahead logging
            # It allows readers to continue reading while a writer is active, which is useful when RoomOS is serving API requests while saving conversation messages.
            conn.execute(WRITE_AHEAD_LOGGING_CONFIG_QUERY)

            with conn:
                conn.execute(CREATE_MESSAGES_TABLE_QUERY)
                conn.execute(CREATE_INDICES_QUERY)

        logger.info(f"Conversation database initialised")


    def add_message(
            self,
            session_id: str, 
            role: ChatMessageRole, 
            content: str, 
            timestamp: str | None = None
    ):
        if not session_id or not session_id.strip():
            raise ValueError("Session ID cannot be empty.")

        if not content or not content.strip():
            raise ValueError("Message content cannot be empty.")

        if not isinstance(role, ChatMessageRole):
            role = ChatMessageRole(role)

        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()

        with closing(self._connect()) as conn:
            with conn:
                insert_query = """
                    INSERT INTO messages (
                        session_id, 
                        role, 
                        content, 
                        timestamp
                    )
                    VALUES (?, ?, ?, ?);
                """
                conn.execute(insert_query, (session_id, role.value, content, timestamp))
        logger.debug(f"Message added to session_id: {session_id}")

    def get_messages(
        self,
        session_id: str,
        limit: int = 20,
    ) -> list[ChatMessageSchema]:

        if limit < 1:
            raise ValueError("Limit must be a positive integer.")

        query = """
            SELECT role, content, timestamp
            FROM (
                SELECT id, role, content, timestamp
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
            )
            ORDER BY id ASC;
        """

        with closing(self._connect()) as conn:
            rows = conn.execute(
                query,
                (session_id, limit),
            ).fetchall()

        return [
            ChatMessageSchema(
                session_id=session_id,
                role=ChatMessageRole(row["role"]),
                content=row["content"],
                timestamp=row["timestamp"],
            )
            for row in rows
        ]

    def health_check(self) -> bool:
        with closing(self._connect()) as conn:
            result = conn.execute("SELECT 1").fetchone()

        return result[0] == 1