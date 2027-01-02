"""Explicit Phase 2 publication of existing evidence-bearing AI26 network inputs.

Two input modes, one producer:

* ``--input`` publishes an explicit JSON object with ``statements`` and ``relations`` arrays.
* ``--from-store`` reads the same typed inputs from the canonical Analysis store: coded DNA
  statements the pipeline already stored under ``plugin_results.dna_statement_coding``, and
  observed actor ties that record metadata already carries.

Neither mode calls a model, codes a source, or changes the human-owned scientific steps. Reading a
stored code is not coding it: the projection keeps the recorded qualifier, evidence span, review
state and provenance, and never infers a tie from co-occurrence, labels or similar names."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

from ..interoperability import DiscourseStatement
from ..knowledge_graph import (
    SNARelation,
)
from .build import build_graph
from .inputs import _text
from .publish import publish_mongo, read_collection, store_inputs, write_json


def _single(values: Iterable[str], name: str, override: str | None) -> str:
    """Derive one provenance identifier, and refuse to guess when the store disagrees."""
    if override and override.strip():
        return override.strip()
    cleaned = sorted({value for value in values if value and value != "unknown"})
    if len(cleaned) == 1:
        return cleaned[0]
    raise ValueError(f"cannot derive a single {name} from the store; pass it explicitly")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--input", type=Path, help="private JSON with statements and relations arrays"
    )
    source.add_argument(
        "--from-store",
        action="store_true",
        help="read coded statements and observed ties from the configured store",
    )
    parser.add_argument("--output", type=Path, required=True, help="private JSON graph output")
    parser.add_argument("--collection", default="ai26__analysis_results")
    parser.add_argument("--records", default="ai26__records")
    parser.add_argument("--run-id")
    parser.add_argument("--codebook-version")
    parser.add_argument("--prompt-version")
    parser.add_argument("--dry-run", action="store_true", help="report counts without writing")
    parser.add_argument(
        "--mongo", action="store_true", help="explicitly publish to configured private DB"
    )
    parser.add_argument(
        "--replace-snapshot",
        action="store_true",
        help="replace a different existing graph instead of refusing it",
    )
    args = parser.parse_args(argv)

    report: dict[str, Any] = {}
    if args.from_store:
        from pymongo import MongoClient

        uri = os.environ["LACLAUGPT_MONGODB_URI"]
        database = os.environ["LACLAUGPT_MONGODB_DATABASE"]
        with MongoClient(uri) as client:
            db = client[database]
            documents = read_collection(db, args.collection, sort_field="created_at")
            records = read_collection(db, args.records, sort_field="source_url")
            statements, relations, report = store_inputs(documents, records)
            run_id = _single((_text(d.get("run_id")) for d in documents), "run ID", args.run_id)
            prompt_versions = report["statements"]["prompt_versions"]
            prompt_version = _single(prompt_versions, "prompt version", args.prompt_version)
            codebook_version = (args.codebook_version or "").strip() or "not-recorded"
            graph = build_graph(
                statements,
                relations,
                run_id=run_id,
                codebook_version=codebook_version,
                prompt_version=prompt_version,
            )
            graph.metadata.update(
                {
                    "producer": "laclaugpt_data_analysis.ai26_graph_publish",
                    "input_mode": "store",
                    "produced_at": datetime.now(UTC).isoformat(),
                    "window": {
                        "analysis_results": len(documents),
                        "records": len(records),
                        "collection": args.collection,
                        "records_collection": args.records,
                    },
                    "statement_report": report["statements"],
                    "relation_report": report["relations"],
                    "coverage_notes": report["notes"],
                }
            )
            if not args.dry_run:
                write_json(graph, args.output)
            if args.mongo and not args.dry_run:
                report["published"] = publish_mongo(
                    graph, db, replace_snapshot=args.replace_snapshot
                )
    else:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        statements = list(data.get("statements", []))
        if "records" in data:
            from ..ai26_dna_graph_input import convert_coded_record

            for record in data["records"]:
                statements.extend(convert_coded_record(record, data["identities"]))
        graph = build_graph(
            [DiscourseStatement.model_validate(s) for s in statements],
            [SNARelation.model_validate(r) for r in data["relations"]],
            run_id=args.run_id or "",
            codebook_version=args.codebook_version or "",
            prompt_version=args.prompt_version or "",
        )
        write_json(graph, args.output)
        if args.mongo:
            from pymongo import MongoClient

            uri = os.environ["LACLAUGPT_MONGODB_URI"]
            database = os.environ["LACLAUGPT_MONGODB_DATABASE"]
            with MongoClient(uri) as client:
                report["published"] = publish_mongo(
                    graph, client[database], replace_snapshot=args.replace_snapshot
                )
    report.update(
        {
            "nodes": len(graph.nodes),
            "edges": len(graph.edges),
            "edges_by_layer": dict(Counter(edge.layer for edge in graph.edges)),
            "metadata": graph.metadata,
        }
    )
    print(json.dumps(report, indent=2, default=str))
    return 0
