"""Serialization and lossless legacy adapters for the canonical research record.

This module is the **stable public surface**: existing imports
(``from laclaugpt_data_analysis.interchange import write_csv``) keep working while the
implementation lives in two focused modules (issue #1005):

* ``interchange_formats`` — the file containers: JSONL, wide CSV (with long-cell
  splitting), and SQLite, in both directions;
* ``interchange_adapters`` — the source shapes: Mongo documents, Collection payloads,
  CyborgAnthropology rows, EP24 legacy rows, and the flat-row dispatcher that picks
  between a nested canonical row and a legacy row.

Choose a container by what the next reader needs:

* **JSONL** — lossless, one canonical record per line, best for pipelines, replay and
  diffing; the record keeps all four layers and every nested field.
* **SQLite** — lossless and queryable, keyed by ``source_url`` (never backend
  identity), upserting on repeat reads; best for local work over a whole corpus.
* **CSV** — the lossless canonical columns *plus* the EP24/dashboard-compatible wide
  projection in one file; best for handing a researcher a spreadsheet, at the cost of
  a wide header and long-cell continuation columns.
* **Bounded research view** — the legacy projection alone (``legacy_projection`` in
  ``research_record``): convenient, but not lossless; it drops fields the old
  dashboards never had, so it is never the archival copy.

Missing-value rules are shared by all containers: an absent scalar is written as an
empty cell, nested sections as ``{}``/``[]`` JSON, and a blank is read back as empty
rather than as the string ``"None"``. Do not re-implement them per container.
"""

from __future__ import annotations

from .interchange_adapters import (
    from_collection_record,
    from_cyborganthropology,
    from_ep24_legacy,
    from_mongo_document,
    from_phase0_mongo_document,
    record_from_flat_row,
    to_mongo_document,
)
from .interchange_formats import (
    CSV_CELL_LIMIT,
    CSV_PART_SEPARATOR,
    NESTED_COLUMNS,
    read_csv,
    read_jsonl,
    read_sqlite,
    record_from_json,
    record_to_flat_row,
    record_to_json,
    write_csv,
    write_jsonl,
    write_sqlite,
)

__all__ = [
    "CSV_CELL_LIMIT",
    "CSV_PART_SEPARATOR",
    "NESTED_COLUMNS",
    "from_collection_record",
    "from_cyborganthropology",
    "from_ep24_legacy",
    "from_mongo_document",
    "from_phase0_mongo_document",
    "read_csv",
    "read_jsonl",
    "read_sqlite",
    "record_from_flat_row",
    "record_from_json",
    "record_to_flat_row",
    "record_to_json",
    "to_mongo_document",
    "write_csv",
    "write_jsonl",
    "write_sqlite",
]
