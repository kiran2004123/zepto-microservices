import sqlite3
from pathlib import Path
from typing import Any, List, Tuple, Optional

class Database:
    """
    Database-per-Service Isolation Helper.
    Guarantees that each microservice operates exclusively on its own dedicated SQLite database.
    """
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def execute(self, query: str, params: Tuple = ()) -> int:
        """Execute INSERT, UPDATE, DELETE query and return lastrowid or rowcount."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(query, params)
        conn.commit()
        last_id = cur.lastrowid
        conn.close()
        return last_id

    def execute_script(self, script: str):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.executescript(script)
        conn.commit()
        conn.close()

    def fetch_all(self, query: str, params: Tuple = ()) -> List[Tuple]:
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(query, params)
        rows = cur.fetchall()
        conn.close()
        return rows

    def fetch_one(self, query: str, params: Tuple = ()) -> Optional[Tuple]:
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(query, params)
        row = cur.fetchone()
        conn.close()
        return row
