"""Restore stored strategy results into another store without inventing or overwriting anything.

The local profile (SQLite) is a real profile, not a scratchpad: a run made offline has to be able to
travel to the canonical MongoDB store when connectivity returns. Restore does exactly one thing — it
re-inserts envelopes by their idempotency key — and therefore cannot change a stored result:

* an envelope already present in the target is a duplicate and is skipped, never merged;
* an envelope that differs only by being newer is still a different key (prompt, codebook, model or
  input changed), so it is stored beside the old one rather than replacing it;
* a failed row travels too, because a gap in the record is part of the record.

    python -m laclaugpt_data_analysis.strategies.restore \
        --sqlite data/strategies.sqlite3 --settings <settings.json>
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from .contract import StrategyResultEnvelope
from .store import SqliteStrategyStore, StrategyStore


class RestoreError(RuntimeError):
    """The restore could not be performed as asked (missing source, unsupported target)."""


def read_sqlite(path: str | Path) -> list[dict]:
    """Read every stored envelope from a SQLite strategy store, in write order."""
    store = SqliteStrategyStore(path=path)
    try:
        return store.read()
    finally:
        store.close()


def restore(documents: Iterable[Mapping], target: StrategyStore) -> tuple[int, int]:
    """Save each envelope into ``target``; return ``(written, duplicates)``.

    Every document is re-validated against the envelope contract before it is written, so a corrupted
    or hand-edited export cannot smuggle a malformed row into the canonical store.
    """
    written = duplicates = 0
    for position, document in enumerate(documents):
        payload = dict(document)
        payload.pop(
            "idempotency_key", None
        )  # derived from the envelope, never trusted from the file
        try:
            envelope = StrategyResultEnvelope.model_validate(payload)
        except Exception as exc:  # noqa: BLE001 - name the position and the class, never the values
            raise RestoreError(
                f"document {position} is not a strategy result ({type(exc).__name__})"
            ) from exc
        if target.save(envelope):
            written += 1
        else:
            duplicates += 1
    return written, duplicates


def main(argv: list[str] | None = None) -> int:
    from .settings import StrategySettings
    from .store import open_store

    parser = argparse.ArgumentParser(description="Restore strategy results into a store")
    parser.add_argument("--sqlite", type=Path, required=True, help="source SQLite strategy store")
    parser.add_argument(
        "--settings", type=Path, required=True, help="settings naming the target store"
    )
    args = parser.parse_args(argv)
    if not args.sqlite.is_file():
        print(f"source store not found: {args.sqlite}")
        return 2
    settings = StrategySettings.load(args.settings)
    documents = read_sqlite(args.sqlite)
    target = open_store(settings)
    try:
        written, duplicates = restore(documents, target)
    except RestoreError as exc:
        print(f"restore refused: {exc}")
        return 2
    finally:
        target.close()
    print(json.dumps({"source_rows": len(documents), "written": written, "duplicates": duplicates}))
    return 0
