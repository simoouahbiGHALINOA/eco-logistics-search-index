"""Logistics shipment and route search index."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .catalog import LogisticsSearchIndex, Shipment
from .search import SearchResult


class EcoLogisticsSearchIndexStore:
    """Compatibility event store retained for existing local integrations."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS events "
                "(sequence INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL)"
            )

    def append(self, payload: dict[str, object]) -> dict[str, object]:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        with closing(sqlite3.connect(self.database)) as connection, connection:
            row = connection.execute(
                "SELECT sequence, digest FROM events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            sequence = 1 if row is None else row[0] + 1
            previous = "0" * 64 if row is None else row[1]
            digest = hashlib.sha256(f"{sequence}{previous}{encoded}".encode()).hexdigest()
            connection.execute(
                "INSERT INTO events(sequence, payload, digest) VALUES (?, ?, ?)",
                (sequence, encoded, digest),
            )
        return {"sequence": sequence, "payload": payload, "digest": digest}

    def verify(self) -> bool:
        previous = "0" * 64
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute(
                "SELECT sequence, payload, digest FROM events ORDER BY sequence"
            ).fetchall()
        for sequence, payload, digest in rows:
            calculated = hashlib.sha256(f"{sequence}{previous}{payload}".encode()).hexdigest()
            if digest != calculated:
                return False
            previous = digest
        return True


__all__ = ["EcoLogisticsSearchIndexStore", "LogisticsSearchIndex", "SearchResult", "Shipment"]
