"""Interchange outputs before and after the #1005 split (synthetic only).

`tests/data/interchange_golden.json` was generated from the pre-split revision with
`/tmp/gen_interchange_golden.py`-style code (kept in the module docstring below): the
same three synthetic records through JSON, flat rows, JSONL, CSV, SQLite and Mongo
documents. The split into `interchange_formats` and `interchange_adapters` must not
change a byte, a column, an order or a missing-value rule.

The extra tests cover the cases the fixture cannot pin cheaply: long cells, repeat
identities and ordering.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from laclaugpt_data_analysis import interchange
from laclaugpt_data_analysis.canonical import CanonicalRecord, ContentSection, SourceSection

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "interchange_golden.json"


def synthetic_records() -> list[CanonicalRecord]:
    minimal = CanonicalRecord(source_url="https://example.org/minimal")
    full = CanonicalRecord(
        source_url="https://example.org/full",
        source=SourceSection(platform="x", author="tester", language="fi", country="FI"),
        content=ContentSection(
            text="Rivinvaihto, “älykäs” kaupunki ja lainausmerkit.\nUusi rivi; pilkku, puolipiste.",
            title="Otsikko: ääkköset & merkit",
            language="fi",
        ),
    )
    sparse = CanonicalRecord(
        source_url="https://example.org/sparse",
        content=ContentSection(text="", title=None, language=None),
    )
    return [minimal, full, sparse]


def dump_sqlite(path: Path):
    connection = sqlite3.connect(path)
    try:
        tables = [
            row[0]
            for row in connection.execute(
                "select name from sqlite_master where type='table' order by name"
            )
        ]
        return {
            table: {
                "columns": [row[1] for row in connection.execute(f"pragma table_info({table})")],
                "rows": [list(row) for row in connection.execute(f"select * from {table}")],
            }
            for table in tables
        }
    finally:
        connection.close()


def test_outputs_match_the_pre_split_golden(tmp_path):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    items = synthetic_records()

    interchange.write_jsonl(tmp_path / "records.jsonl", items)
    interchange.write_csv(tmp_path / "records.csv", items)
    interchange.write_sqlite(tmp_path / "records.sqlite", items)

    assert [interchange.record_to_json(item) for item in items] == golden["record_json"]
    assert [interchange.record_to_flat_row(item) for item in items] == golden["flat_rows"]
    assert (tmp_path / "records.jsonl").read_text(encoding="utf-8") == golden["jsonl"]
    assert (tmp_path / "records.csv").read_text(encoding="utf-8") == golden["csv"]
    assert dump_sqlite(tmp_path / "records.sqlite") == golden["sqlite"]
    assert [interchange.to_mongo_document(item) for item in items] == golden["mongo"]
    assert [interchange.record_from_json(interchange.record_to_json(item)) for item in items]


def test_roundtrips_and_empty_inputs_match_the_golden(tmp_path):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    items = synthetic_records()

    interchange.write_jsonl(tmp_path / "r.jsonl", items)
    interchange.write_csv(tmp_path / "r.csv", items)
    interchange.write_sqlite(tmp_path / "r.sqlite", items)
    digests = {
        "jsonl": [
            __import__("hashlib")
            .sha256(
                json.dumps(
                    item.model_dump(mode="json"), ensure_ascii=False, sort_keys=True
                ).encode()
            )
            .hexdigest()
            for item in interchange.read_jsonl(tmp_path / "r.jsonl")
        ],
        "csv": [
            __import__("hashlib")
            .sha256(
                json.dumps(
                    item.model_dump(mode="json"), ensure_ascii=False, sort_keys=True
                ).encode()
            )
            .hexdigest()
            for item in interchange.read_csv(tmp_path / "r.csv")
        ],
        "sqlite": [
            __import__("hashlib")
            .sha256(
                json.dumps(
                    item.model_dump(mode="json"), ensure_ascii=False, sort_keys=True
                ).encode()
            )
            .hexdigest()
            for item in interchange.read_sqlite(tmp_path / "r.sqlite")
        ],
    }
    assert digests == {key: golden["roundtrip"][key] for key in digests}

    interchange.write_jsonl(tmp_path / "empty.jsonl", [])
    interchange.write_csv(tmp_path / "empty.csv", [])
    interchange.write_sqlite(tmp_path / "empty.sqlite", [])
    assert (tmp_path / "empty.jsonl").read_text(encoding="utf-8") == golden["empty"]["jsonl"]
    assert (tmp_path / "empty.csv").read_text(encoding="utf-8") == golden["empty"]["csv"]
    assert interchange.read_jsonl(tmp_path / "empty.jsonl") == []
    assert interchange.read_csv(tmp_path / "empty.csv") == []
    assert interchange.read_sqlite(tmp_path / "empty.sqlite") == []
    assert interchange.read_jsonl(tmp_path / "does-not-exist.jsonl") == []


def test_long_cell_is_split_and_rejoined_exactly(tmp_path):
    long_text = "x" * (interchange.CSV_CELL_LIMIT * 2 + 17)
    record = CanonicalRecord(
        source_url="https://example.org/long",
        content=ContentSection(text=long_text),
    )
    interchange.write_csv(tmp_path / "long.csv", [record])

    header = (tmp_path / "long.csv").read_text(encoding="utf-8").splitlines()[0]
    assert f"content{interchange.CSV_PART_SEPARATOR}2" in header
    assert f"content{interchange.CSV_PART_SEPARATOR}3" in header

    [restored] = interchange.read_csv(tmp_path / "long.csv")
    assert restored.content.text == long_text


def test_repeat_identity_upserts_in_sqlite_and_appends_in_csv(tmp_path):
    record = CanonicalRecord(
        source_url="https://example.org/repeat", content=ContentSection(text="same")
    )
    interchange.write_sqlite(tmp_path / "repeat.sqlite", [record, record])
    with sqlite3.connect(tmp_path / "repeat.sqlite") as connection:
        assert connection.execute("select count(*) from canonical_records").fetchone()[0] == 1

    interchange.write_csv(tmp_path / "repeat.csv", [record, record])
    assert len(interchange.read_csv(tmp_path / "repeat.csv")) == 2


def test_sqlite_read_is_ordered_by_source_identity(tmp_path):
    records = [
        CanonicalRecord(source_url="https://example.org/c"),
        CanonicalRecord(source_url="https://example.org/a"),
        CanonicalRecord(source_url="https://example.org/b"),
    ]
    interchange.write_sqlite(tmp_path / "ordered.sqlite", records)
    assert [item.source_url for item in interchange.read_sqlite(tmp_path / "ordered.sqlite")] == [
        "https://example.org/a",
        "https://example.org/b",
        "https://example.org/c",
    ]
