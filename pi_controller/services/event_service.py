
import json
import logging
import sqlite3
import threading

from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


class RoomEventService:
    """Service for persisting and retrieving events in a SQLite database"""
    def __init__(self, database_path: str = "data/room_events.sqlite3"):
        path = Path(database_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._db = sqlite3.connect(
            str(path),
            check_same_thread=False,
        )
        self._db.row_factory = sqlite3.Row

        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")

            self._db.execute("""
                CREATE TABLE IF NOT EXISTS room_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    data_json TEXT NOT NULL DEFAULT '{}'
                )
            """)

            self._db.execute("""
                CREATE INDEX IF NOT EXISTS idx_room_events_time
                ON room_events(occurred_at DESC)
            """)

            self._db.execute("""
                CREATE INDEX IF NOT EXISTS idx_room_events_source
                ON room_events(source, occurred_at DESC)
            """)

            self._db.commit()

    def publish(
        self,
        event_type: str,
        source: str,
        data: dict | None = None,
    ) -> dict:
        if not event_type or not source:
            raise ValueError("Event type and source are required.")

        payload = json.dumps(data or {}, allow_nan=False)
        
        if len(payload) > 16_384:
            raise ValueError("Event payload is too large.")

        occurred_at = datetime.now(timezone.utc).isoformat()

        with self._lock:
            cursor = self._db.execute(
                """
                INSERT INTO room_events (
                    event_type,
                    source,
                    occurred_at,
                    data_json
                )
                VALUES (?, ?, ?, ?)
                """,
                (event_type, source, occurred_at, payload),
            )

            self._db.commit()

            return {
                "id": cursor.lastrowid,
                "event_type": event_type,
                "source": source,
                "occurred_at": occurred_at,
                "data": data or {},
            }

    def get_events(
        self,
        limit: int = 20,
        source: str | None = None,
        event_type: str | None = None,
    ) -> list[dict]:
        limit = max(1, min(limit, 100))

        query = """
            SELECT id, event_type, source, occurred_at, data_json
            FROM room_events
            WHERE 1 = 1
        """
        parameters = []

        if source:
            query += " AND source = ?"
            parameters.append(source)

        if event_type:
            query += " AND event_type = ?"
            parameters.append(event_type)

        query += " ORDER BY id DESC LIMIT ?"
        parameters.append(limit)

        with self._lock:
            rows = self._db.execute(
                query,
                parameters,
            ).fetchall()

        return [
            {
                "id": row["id"],
                "event_type": row["event_type"],
                "source": row["source"],
                "occurred_at": row["occurred_at"],
                "data": json.loads(row["data_json"]),
            }
            for row in rows
        ]

    def close(self):
        with self._lock:
            self._db.close()
            logger.info("Room event database closed.")
