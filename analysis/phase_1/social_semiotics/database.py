"""SQLite checkpoint store, dedicated to the new pipeline."""

import sqlite3
from pathlib import Path

from .models import Record, Source


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS phase1 (source_url TEXT PRIMARY KEY, record TEXT NOT NULL)"
        )

    def load(self, source: Source) -> Record:
        row = self.connection.execute(
            "SELECT record FROM phase1 WHERE source_url = ?", (source.source_url,)
        ).fetchone()
        if row:
            record = Record.model_validate_json(row[0])
            if record.source != source:
                raise ValueError("Source changed; use a new checkpoint database")
            return record
        return Record(source=source)

    def save(self, record: Record) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO phase1 VALUES (?, ?) ON CONFLICT(source_url) "
                "DO UPDATE SET record = excluded.record",
                (record.source.source_url, record.model_dump_json()),
            )

    def close(self) -> None:
        self.connection.close()
