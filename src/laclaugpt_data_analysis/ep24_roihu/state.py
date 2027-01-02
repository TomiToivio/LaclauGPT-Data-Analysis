"""SQLite state for the EP24 Roihu reprocessing (#1049).

`StageResult` is the record of one stage attempt; `EP24State` owns the SQLite file: the
records/stages/failures tables, per-stage payload caching keyed by fingerprint (a new
fingerprint invalidates downstream stages), the normalised Phase 1 evidence tables,
run metadata and the row read-back used by the export.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..roihu_common import stable_json
from .constants import STAGES


@dataclass(frozen=True)
class StageResult:
    record_id: str
    stage: str
    fingerprint: str
    status: str
    payload: dict[str, Any]
    error: str = ""


class EP24State:
    """Explicit SQLite state plus normalized Phase 1 evidence tables."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def _init(self) -> None:
        evidence_tables = (
            "representations",
            "media_assets",
            "source_units",
            "alignments",
            "asr",
            "ocr",
            "frames",
            "social_semiotic_preanalysis",
            "relations",
            "legacy_annotations",
            "discourse_analysis",
            "postprocess",
            "comparative_analysis",
            "uncertainties",
        )
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS records(
                    record_id TEXT PRIMARY KEY,country TEXT,language TEXT,source_file TEXT,
                    row_number INTEGER,source_fingerprint TEXT,legacy_fingerprint TEXT,raw_json TEXT
                );
                CREATE TABLE IF NOT EXISTS stages(
                    record_id TEXT,stage TEXT,fingerprint TEXT,status TEXT,attempt_count INTEGER,
                    payload_json TEXT,error TEXT,updated_at REAL,PRIMARY KEY(record_id,stage)
                );
                CREATE TABLE IF NOT EXISTS failures(
                    record_id TEXT,stage TEXT,error TEXT,updated_at REAL
                );
                CREATE TABLE IF NOT EXISTS run_metadata(key TEXT PRIMARY KEY,value TEXT);
                """
            )
            for table in evidence_tables:
                db.execute(
                    f"""CREATE TABLE IF NOT EXISTS {table}(
                        record_id TEXT NOT NULL,item_id TEXT NOT NULL,payload_json TEXT NOT NULL,
                        fingerprint TEXT NOT NULL,created_at REAL NOT NULL,
                        PRIMARY KEY(record_id,item_id)
                    )"""
                )

    def upsert(
        self,
        record_id: str,
        country: str,
        language: str,
        source_file: str,
        row_number: int,
        source_fp: str,
        legacy_fp: str,
        row: dict[str, Any],
    ) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO records VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(record_id) DO UPDATE SET
                country=excluded.country,language=excluded.language,source_file=excluded.source_file,
                row_number=excluded.row_number,source_fingerprint=excluded.source_fingerprint,
                legacy_fingerprint=excluded.legacy_fingerprint,raw_json=excluded.raw_json""",
                (
                    record_id,
                    country,
                    language,
                    source_file,
                    row_number,
                    source_fp,
                    legacy_fp,
                    stable_json(row),
                ),
            )

    def cached(self, record_id: str, stage: str, fingerprint: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM stages WHERE record_id=? AND stage=?", (record_id, stage)
            ).fetchone()
        return (
            json.loads(row["payload_json"])
            if row and row["status"] == "ok" and row["fingerprint"] == fingerprint
            else None
        )

    def write(self, result: StageResult) -> None:
        with self.connect() as db:
            previous = db.execute(
                "SELECT attempt_count FROM stages WHERE record_id=? AND stage=?",
                (result.record_id, result.stage),
            ).fetchone()
            attempts = (int(previous["attempt_count"]) if previous else 0) + 1
            db.execute(
                """INSERT INTO stages VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(record_id,stage) DO UPDATE SET
                fingerprint=excluded.fingerprint,status=excluded.status,
                attempt_count=excluded.attempt_count,payload_json=excluded.payload_json,
                error=excluded.error,updated_at=excluded.updated_at""",
                (
                    result.record_id,
                    result.stage,
                    result.fingerprint,
                    result.status,
                    attempts,
                    stable_json(result.payload),
                    result.error,
                    time.time(),
                ),
            )
            if result.status != "ok":
                db.execute(
                    "INSERT INTO failures VALUES(?,?,?,?)",
                    (result.record_id, result.stage, result.error, time.time()),
                )
            else:
                index = STAGES.index(result.stage)
                for downstream in STAGES[index + 1 :]:
                    db.execute(
                        "DELETE FROM stages WHERE record_id=? AND stage=? AND fingerprint<>?",
                        (result.record_id, downstream, result.fingerprint),
                    )

    def evidence(
        self, table: str, record_id: str, item_id: str, payload: Any, fingerprint: str
    ) -> None:
        allowed = {
            "representations",
            "media_assets",
            "source_units",
            "alignments",
            "asr",
            "ocr",
            "frames",
            "social_semiotic_preanalysis",
            "relations",
            "legacy_annotations",
            "discourse_analysis",
            "postprocess",
            "comparative_analysis",
            "uncertainties",
        }
        if table not in allowed:
            raise ValueError(f"unsupported evidence table: {table}")
        with self.connect() as db:
            db.execute(
                f"""INSERT INTO {table}(record_id,item_id,payload_json,fingerprint,created_at)
                VALUES(?,?,?,?,?) ON CONFLICT(record_id,item_id) DO UPDATE SET
                payload_json=excluded.payload_json,fingerprint=excluded.fingerprint,
                created_at=excluded.created_at""",
                (record_id, item_id, stable_json(payload), fingerprint, time.time()),
            )

    def metadata(self, key: str, value: Any) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO run_metadata VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, stable_json(value)),
            )

    def rows(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            records = db.execute("SELECT * FROM records ORDER BY country,row_number").fetchall()
            stages = db.execute("SELECT * FROM stages").fetchall()
        stage_map = {(row["record_id"], row["stage"]): row for row in stages}
        output: list[dict[str, Any]] = []
        for rec in records:
            row = json.loads(rec["raw_json"])
            row.update(
                {
                    "ep24_record_id": rec["record_id"],
                    "ep24_country": rec["country"],
                    "ep24_language": rec["language"],
                    "ep24_source_file": rec["source_file"],
                    "ep24_source_row": rec["row_number"],
                    "ep24_source_fingerprint": rec["source_fingerprint"],
                    "ep24_legacy_fingerprint": rec["legacy_fingerprint"],
                }
            )
            for stage in STAGES:
                item = stage_map.get((rec["record_id"], stage))
                row[f"ep24_{stage}_status"] = item["status"] if item else ""
                row[f"ep24_{stage}_error"] = item["error"] if item else ""
                row[f"ep24_{stage}_json"] = item["payload_json"] if item else ""
            output.append(row)
        return output
