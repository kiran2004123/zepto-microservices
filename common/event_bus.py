import sqlite3
import json
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from common.config import BASE_DIR

EVENT_DB_PATH = BASE_DIR / "events.db"

class EventBus:
    """
    Lightweight Event-Driven Async Message Broker implementing Eventual Consistency.
    Allows microservices to publish and subscribe to domain events without direct coupling.
    """
    def __init__(self, db_path: Path = EVENT_DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at REAL NOT NULL,
                processed_at REAL
            )
        """)
        conn.commit()
        conn.close()

    def publish(self, topic: str, payload: Dict[str, Any]) -> int:
        """Publish an event asynchronously to the event bus."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        now = time.time()
        cur.execute(
            "INSERT INTO events (topic, payload, status, created_at) VALUES (?, ?, 'PENDING', ?)",
            (topic, json.dumps(payload), now)
        )
        event_id = cur.lastrowid
        conn.commit()
        conn.close()
        return event_id

    def fetch_pending(self, topic: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch pending events for subscribers."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        if topic:
            cur.execute("SELECT id, topic, payload, created_at FROM events WHERE topic = ? AND status = 'PENDING' ORDER BY id ASC", (topic,))
        else:
            cur.execute("SELECT id, topic, payload, created_at FROM events WHERE status = 'PENDING' ORDER BY id ASC")
        rows = cur.fetchall()
        conn.close()
        
        events = []
        for r in rows:
            events.append({
                "id": r[0],
                "topic": r[1],
                "payload": json.loads(r[2]),
                "created_at": r[3]
            })
        return events

    def mark_processed(self, event_id: int):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("UPDATE events SET status = 'PROCESSED', processed_at = ? WHERE id = ?", (time.time(), event_id))
        conn.commit()
        conn.close()

event_bus = EventBus()
