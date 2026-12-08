"""Phase 2 command line: read an evidence envelope and/or a Stage 2 result, store the document.

Two ways in, because the expensive part (the model call) should be runnable separately from the
structural part:

    python -m phase2.run --evidence evidence.json --model qwen3:32b \\
        --project-id ai26 --collection-id ai26 --database laclaugpt --save

    python -m phase2.run --evidence evidence.json --result analysis.json \\
        --model qwen3:32b --project-id ai26 --collection-id ai26 --dry-run

``--dry-run`` prints the document instead of writing it. Nothing is written without ``--save``.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from .schema import PROMPT_VERSION, DiscourseAnalysis, InputRecord
from .store import upsert_document
from .structured_output import build_document, stored_view


def _graph_context(labels: list[str]) -> list[dict[str, Any]]:
    """Only when FalkorDB is explicitly enabled; otherwise an empty list, silently."""
    try:
        from laclaugpt_data_analysis.falkordb_graph import FalkorDBClient, FalkorDBConfig
    except Exception:  # noqa: BLE001 - optional at import time
        return []
    config = FalkorDBConfig()
    if not getattr(config, "enabled", False):
        return []
    try:
        from .graph_context import context_for
    except Exception:  # noqa: BLE001
        return []
    return context_for(FalkorDBClient(config), labels)


def _collection(database: str, collection_name: str):
    from pymongo import MongoClient

    uri = os.environ.get("LACLAUGPT_MONGODB_URI") or os.environ.get("MONGODB_URI")
    if not uri:
        raise SystemExit("--save needs LACLAUGPT_MONGODB_URI (or MONGODB_URI) in the environment")
    client = MongoClient(uri, serverSelectionTimeoutMS=8000)
    return client[database][collection_name]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence", type=Path, required=True, help="explicit JSON evidence envelope"
    )
    parser.add_argument(
        "--result", type=Path, default=None, help="pre-computed Stage 2 result JSON"
    )
    parser.add_argument(
        "--model", required=True, help="model that produced (or will produce) the reading"
    )
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--collection-id", required=True)
    parser.add_argument("--prompt-version", default=PROMPT_VERSION)
    parser.add_argument(
        "--graph-context", action="store_true", help="add read-only project graph context"
    )
    parser.add_argument("--database", default="laclaugpt")
    parser.add_argument("--collection", default="phase2__analyses")
    parser.add_argument("--save", action="store_true", help="write to MongoDB")
    parser.add_argument("--dry-run", action="store_true", help="print the document; write nothing")
    args = parser.parse_args(argv)

    record = InputRecord.model_validate_json(args.evidence.read_text(encoding="utf-8"))

    if args.result is not None:
        result = DiscourseAnalysis.model_validate_json(args.result.read_text(encoding="utf-8"))
    else:
        from .schema import locked

        result = locked.analyse(record, args.model)

    context: list[dict[str, Any]] = []
    if args.graph_context:
        labels = [node.label for node in result.nodes]
        context = _graph_context(labels)

    document = build_document(
        record,
        result,
        model=args.model,
        project_id=args.project_id,
        collection_id=args.collection_id,
        prompt_version=args.prompt_version,
        graph_context=context,
    )

    if args.save and not args.dry_run:
        outcome = upsert_document(_collection(args.database, args.collection), document)
        print(
            json.dumps(
                {"saved": outcome, "view": stored_view(document)}, ensure_ascii=False, indent=2
            )
        )
        return 0

    print(
        json.dumps(
            {"document": document, "view": stored_view(document)}, ensure_ascii=False, indent=2
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
