"""Explicit Phase 2 publication of existing evidence-bearing AI26 network inputs.

Two input modes, one producer:

* ``--input`` publishes an explicit JSON object with ``statements`` and ``relations`` arrays.
* ``--from-store`` reads the same typed inputs from the canonical Analysis store: coded DNA
  statements the pipeline already stored under ``plugin_results.dna_statement_coding``, and
  observed actor ties that record metadata already carries.

Neither mode calls a model, codes a source, or changes the human-owned scientific steps. Reading a
stored code is not coding it: the projection keeps the recorded qualifier, evidence span, review
state and provenance, and never infers a tie from co-occurrence, labels or similar names.

Implementations live in the sibling modules (inputs, statements, relations, build, publish, cli);
this package re-exports the surface the old single module exposed so existing imports keep working.
"""

from __future__ import annotations

from .build import (
    build_graph,
)
from .cli import (
    _single,
    main,
)
from .inputs import (
    _STANCE_UNKNOWN,
    HANDLE,
    PROJECT_ID,
    RETWEET_PREFIX,
    StoredRelations,
    StoredStatements,
    _confidence,
    _digest,
    _mapping,
    _review_status,
    _rows,
    _text,
    _timestamp,
)
from .publish import (
    publish_mongo,
    read_collection,
    store_inputs,
    write_json,
)
from .relations import (
    _actor_id,
    relations_from_records,
)
from .statements import (
    _coding,
    _statement,
    statements_from_results,
)

__all__ = [
    "HANDLE",
    "PROJECT_ID",
    "RETWEET_PREFIX",
    "StoredRelations",
    "StoredStatements",
    "_STANCE_UNKNOWN",
    "_actor_id",
    "_coding",
    "_confidence",
    "_digest",
    "_mapping",
    "_review_status",
    "_rows",
    "_single",
    "_statement",
    "_text",
    "_timestamp",
    "build_graph",
    "main",
    "publish_mongo",
    "read_collection",
    "relations_from_records",
    "statements_from_results",
    "store_inputs",
    "write_json",
]
