"""Export Noopunk Qwen phase-2 results into the shared AI26 results ledger (#898).

The Noopunk Qwen batch writes its analysis into SQLite stores under `--workdir`
(`analysis/run.py`, docs/AI26_NOOPUNK_ANALYSIS.md). Nothing from that path ever
reached `ai26__analysis_results`, so the authorised researcher dashboards, which
read that collection only, could not see what the Qwen leg concluded.

This tool is the deliberate, explicit exception to the "distributed worker owns
durable results" rule: it is run by hand on Noopunk after a Qwen batch, reads the
phase-2 store read-only, and inserts one canonical result document per
`discourse_analysis` step that finished with `done`.

Document shape mirrors the distributed writer (task_queue/mongo_store.py:
project_id, run_id, idempotency_key, source_url, result, provenance,
generation_fingerprint, created_at) so the dashboard read path needs no change.
The same uniqueness/supersede semantics apply: one current row per
(project_id, run_id, source_url); a re-export with a changed fingerprint
supersedes rather than duplicates.

Usage (dry-run by default):

    python tools/export_noopunk_results.py \
        --workdir data/analysis/noopunk-20261212T184007Z \
        --run-id ai26-noopunk-qwen-20261212T184007Z \
        --mongo-database spectacleScraper          # or env LACLAUGPT_MONGODB_DATABASE
    # repeat with --apply to write

Requires pymongo and the LACLAUGPT_MONGODB_URI env var (or --mongo-uri).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

PROJECT_ID = "ai26"
#: Bumped when the published document shape changes, so a corrected export supersedes rather than
#: skipping on an unchanged analysis.
ENVELOPE_VERSION = "canonical-record/1"
MODEL = "qwen3.8-flash"
#: Provenance defaults preserved so the exporter stays honest for the Qwen path and the
#: 2026-12-14 rows keep their shape; the NooPunk publisher overrides both from the batch sidecar.
EXECUTION = "qwen-cloud"
PROVIDER = "dashscope"
STEP = "discourse_analysis"
#: The host whose batch is exported. NooPunk is the default and keeps the historical key shape
#: (``noopunk-qwen:``); another exporting host passes ``--machine`` so its rows say where they came from.
MACHINE = "noopunk"


def iter_done_phase2(phase2: Path) -> Iterable[dict[str, Any]]:
    """One dict per finished discourse_analysis row, JSON output parsed."""
    if not phase2.is_file():
        raise FileNotFoundError(f"phase-2 store not found: {phase2}")
    conn = sqlite3.connect(f"file:{phase2}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT project_id, source_id, status, output, error, reason, updated_at"
            " FROM step_results WHERE step = ? AND project_id COLLATE BINARY = ?",
            (STEP, PROJECT_ID),
        ).fetchall()
    finally:
        conn.close()
    for row in rows:
        if str(row["status"] or "").strip().casefold() != "done":
            continue
        if not row["source_id"] or not row["output"]:
            continue
        yield {
            "project_id": row["project_id"],
            "source_id": row["source_id"],
            "status": row["status"],
            "output": json.loads(row["output"]),
            "reason": row["reason"] or "",
            "updated_at": row["updated_at"] or "",
        }


def fingerprint(doc: Mapping[str, Any], *, envelope: str = ENVELOPE_VERSION) -> str:
    """Generation fingerprint: the serialised output *and* the envelope it is published in.

    Hashing only the output meant a corrected envelope could never replace a row it had already
    written: the output was identical, so the writer skipped the document and the broken shape
    survived. The envelope version is part of what is published, so it is part of the fingerprint.
    """
    import hashlib

    payload = json.dumps(
        {"output": doc["output"], "envelope": envelope}, ensure_ascii=False, sort_keys=True
    ).encode()
    return hashlib.sha256(payload).hexdigest()[:16]


#: Short tag for the physical idempotency key, by provider. ``dashscope`` keeps
#: the original ``qwen`` so existing rows and their keys are untouched; a run from
#: another provider must not be filed under a Qwen name.
_IDEMPOTENCY_TAGS = {"dashscope": "qwen", "ollama-cloud": "ollamacloud"}


def idempotency_tag(provider: str = PROVIDER) -> str:
    """Return the short provider tag used in ``idempotency_key``."""
    return _IDEMPOTENCY_TAGS.get(provider, provider.replace("-", "").replace("_", ""))


def idempotency_key(source_id: str, machine: str = MACHINE, tag: str = "qwen") -> str:
    return f"{machine}-{tag}:{source_id}"


def build_documents(
    phase2: Path,
    *,
    run_id: str,
    records: Mapping[str, Mapping[str, Any]],
    project_id: str = PROJECT_ID,
    model: str = MODEL,
    execution: str = EXECUTION,
    provider: str = PROVIDER,
    machine: str = MACHINE,
    exported_at: datetime | None = None,
) -> list[dict[str, Any]]:
    """Map finished phase-2 rows onto the canonical result envelope (pure mapping).

    ``result`` is the **canonical record document** for the source, with the Qwen narrative and
    analysis state attached -- not a bag holding only the phase-2 output.

    That distinction is the whole point of this function. The first version of this exporter wrote
    ``result = {"analysis": <phase-2 output>}`` on the assumption that the distributed writer used
    the same key. It does not: the distributed writer stores the *whole* record, so every reader
    (``ai26_database.load_ai26_snapshot`` and the dashboards built on it) looks for
    ``result.content``, ``result.evidence``, ``result.analysis.status`` and
    ``result.human_readable.markdown``. Results written the old way reached the ledger and were
    still invisible: six Noopunk rows sat in ``ai26__analysis_results`` while the researcher view
    reported the same documents as ``collection-only``.

    So: take the record the collection leg already stored, attach what analysis added, and publish
    that. A row whose source record cannot be found is *not* exported -- a result without its
    content and evidence is exactly the invisible row this repairs.
    """
    if project_id != PROJECT_ID:
        raise ValueError("This exporter only supports ai26")
    stamped = exported_at or datetime.now(timezone.utc)
    docs: list[dict[str, Any]] = []
    for row in iter_done_phase2(phase2):
        source_url = str(row["source_id"]).strip()
        if not source_url:
            continue
        record = records.get(source_url)
        if not record:
            continue
        result = {key: value for key, value in record.items() if key != "_id"}
        text = str((result.get("content") or {}).get("text") or "")
        if not text:
            continue
        completed = str(row.get("updated_at") or "").strip() or stamped.isoformat()
        output = row["output"] if isinstance(row["output"], dict) else {"analysis": row["output"]}
        narrative = str(output.get("analysis") or "").strip()
        if not narrative:
            continue

        analysis = dict(result.get("analysis") or {})
        analysis["status"] = "analyzed"
        analysis["completed_at"] = completed
        # Never invent a summary: the collection leg already wrote one, and an empty field is an
        # honest "not summarised" where a fabricated sentence would be a scientific claim.
        analysis.setdefault("summary", "")
        analysis["model_runs"] = [
            *(analysis.get("model_runs") or []),
            {
                "requested_mode": execution,
                "requested_model": model,
                "resolved_model": model,
                "actual_mode": execution,
                "provider": provider,
                "completed_at": completed,
                "prompt_id": output.get("prompt_id"),
                "prompt_version": output.get("prompt_version"),
                "prompt_sha256": output.get("prompt_sha256"),
                "evidence_modes": output.get("evidence_modes"),
            },
        ]
        result["analysis"] = analysis

        human = dict(result.get("human_readable") or {})
        human["markdown"] = narrative
        human["generated_at"] = completed
        human["generator"] = f"{execution}:{model}"
        result["human_readable"] = human

        docs.append(
            {
                "project_id": project_id,
                "run_id": run_id,
                "idempotency_key": idempotency_key(
                    source_url, machine, idempotency_tag(provider)
                ),
                "source_url": source_url,
                "result": result,
                "provenance": {
                    "machine": machine,
                    "execution": execution,
                    "provider": provider,
                    "model": model,
                    "producer": "analysis/run.py",
                    "exporter": "tools/export_noopunk_results.py",
                    "exported_at": stamped.isoformat(),
                },
                "generation_fingerprint": fingerprint(row),
                "created_at": stamped,
            }
        )
    return docs


def generation_id(document: Mapping[str, Any]) -> str:
    """Deterministic identity of one *generation* of a source's result.

    The live collection's unique index keys an individual row; an append-only
    history needs every generation to be its own row, so the key includes the
    content fingerprint. Same source, same content, same id; new content, new id.
    """
    parts = (
        str(document.get("project_id") or ""),
        str(document.get("run_id") or ""),
        str(document.get("idempotency_key") or ""),
        str(document.get("generation_fingerprint") or ""),
    )
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _supports_transactions(collection: Any) -> bool:
    """True when the deployment can actually run a multi-document transaction.

    Capability-by-hasattr is not enough: every pymongo client exposes ``start_session`` even when it is
    connected to a standalone mongod, so the check used to answer True and the real refusal only arrived
    from the server ("Transaction numbers are only allowed on a replica set member or mongos") *after* the
    replacement had been entered. Measured against mongod 8.0.4 on 2026-12-17 (#394). Ask the topology, and
    keep the attribute check only for clients that expose no topology at all.
    """
    database = getattr(collection, "database", None)
    client = getattr(database, "client", None)
    if client is None:
        return False
    # Ask the server, not the client's opinion about it: a `directConnection=true` URI reports the
    # topology as "Single" even when the deployment is a replica set (measured 2026-12-17), and refusing
    # there would block a legitimate transactional deployment.
    hello: Mapping[str, Any] = {}
    try:
        hello = dict(database.command("hello"))
    except Exception:  # noqa: BLE001 - an old server, a fake, or a closed socket
        hello = {}
    if hello.get("setName") or hello.get("msg") == "isdbgrid":
        return True
    topology = getattr(client, "topology_description", None)
    topology_type = getattr(topology, "topology_type", None)
    if topology_type is not None:
        name = getattr(topology_type, "name", str(topology_type))
        return "ReplicaSet" in name or "Sharded" in name
    return hasattr(client, "start_session")


def _logical_key(document: Mapping[str, Any]) -> str:
    """Legacy rows have only their original idempotency key."""
    return str(document.get("logical_idempotency_key") or document["idempotency_key"])


def _successor(document: Mapping[str, Any], predecessor: Mapping[str, Any]) -> dict[str, Any]:
    """Keep the original logical key while assigning a unique physical successor key."""
    logical = _logical_key(document)
    identity = json.dumps(
        [
            document["project_id"],
            document["run_id"],
            logical,
            predecessor["idempotency_key"],
            document["generation_fingerprint"],
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    successor = dict(document)
    successor["logical_idempotency_key"] = logical
    machine = str((document.get("provenance") or {}).get("machine") or MACHINE)
    successor["idempotency_key"] = (
        f"{machine}-generation:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
    )
    successor["generation_id"] = generation_id(successor)
    return successor


def write_documents(collection: Any, documents: Iterable[dict[str, Any]]) -> dict[str, int]:
    """Append generations under the existing unique physical idempotency index.

    The caller must hold the existing single-writer lease. First inserts retain
    their original key; replacements have a predecessor-bound successor key so
    even A→B→A creates distinct rows. No index change or historical rewrite is
    needed. Replacement requires a transaction and a still-current predecessor.
    """
    counts = {"current": 0, "superseded": 0, "skipped": 0}
    batch = list(documents)
    if any(doc.get("project_id") != PROJECT_ID for doc in batch):
        raise ValueError("Refusing batch outside ai26")
    transactional = _supports_transactions(collection)
    projection = {
        "_id": 1,
        "idempotency_key": 1,
        "logical_idempotency_key": 1,
        "generation_fingerprint": 1,
    }
    for document in batch:
        doc = dict(document)
        doc["generation_id"] = generation_id(doc)
        query = {
            "project_id": doc["project_id"],
            "run_id": doc["run_id"],
            "source_url": doc["source_url"],
            "superseded_by": {"$exists": False},
        }
        current = collection.find_one(query, projection)
        if current is None:
            collection.insert_one(doc)
            counts["current"] += 1
            continue
        if _logical_key(current) != _logical_key(doc):
            raise RuntimeError("Current result belongs to another logical identity")
        if current.get("generation_fingerprint") == doc["generation_fingerprint"]:
            counts["skipped"] += 1
            continue
        if not transactional:
            raise RuntimeError("Refusing a non-atomic supersede: transactions are required")
        with collection.database.client.start_session() as session:
            with session.start_transaction():
                # Do not silently supersede a generation that changed since the outer read.
                predecessor = collection.find_one(query, projection, session=session)
                if predecessor != current:
                    raise RuntimeError("Current generation changed before replacement")
                successor = _successor(doc, predecessor)
                collection.insert_one(successor, session=session)
                changed = collection.update_one(
                    {"_id": predecessor["_id"], "superseded_by": {"$exists": False}},
                    {"$set": {"superseded_by": successor["generation_id"]}},
                    session=session,
                )
                if changed.matched_count != 1:
                    raise RuntimeError("Current generation changed during replacement")
        counts["superseded"] += 1
        counts["current"] += 1
    return counts


def load_records(args: argparse.Namespace, source_urls: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Read the source records a batch analysed, so the result envelope can be the record itself."""
    wanted = [url for url in dict.fromkeys(source_urls) if url]
    if not wanted:
        return {}
    collection = mongo_collection(args, name="ai26__records")
    found: dict[str, dict[str, Any]] = {}
    cursor = collection.find({"source_url": {"$in": wanted}})
    for document in cursor:
        url = str(document.get("source_url") or "").strip()
        if url:
            found[url] = document
    return found


def mongo_collection(args: argparse.Namespace, *, name: str = "ai26__analysis_results"):
    import pymongo

    uri = args.mongo_uri or os.environ.get("LACLAUGPT_MONGODB_URI", "")
    database = args.mongo_database or os.environ.get("LACLAUGPT_MONGODB_DATABASE", "")
    if not uri:
        raise RuntimeError("--mongo-uri or LACLAUGPT_MONGODB_URI is required")
    if not database:
        raise RuntimeError("--mongo-database or LACLAUGPT_MONGODB_DATABASE is required")
    client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=15_000)
    return client[database][name]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workdir",
        type=Path,
        required=True,
        help="Qwen batch workdir holding phase_2.sqlite3 (and items.json)",
    )
    parser.add_argument(
        "--phase2",
        type=Path,
        default=None,
        help="explicit path to phase_2.sqlite3 (default <workdir>/phase_2.sqlite3)",
    )
    parser.add_argument(
        "--run-id", required=True, help="ledger run id, e.g. ai26-noopunk-qwen-20261212T184007Z"
    )
    parser.add_argument("--project-id", choices=[PROJECT_ID], default=PROJECT_ID)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--execution", default=EXECUTION)
    parser.add_argument("--provider", default=PROVIDER)
    parser.add_argument("--machine", default=MACHINE, help="host whose batch is exported (default noopunk)")
    parser.add_argument("--mongo-uri", default="")
    parser.add_argument("--mongo-database", default="")
    parser.add_argument(
        "--apply", action="store_true", help="write to the ledger (default is dry-run)"
    )
    args = parser.parse_args(argv)
    phase2 = args.phase2 or (args.workdir / "phase_2.sqlite3")
    wanted = [str(row["source_id"]).strip() for row in iter_done_phase2(phase2)]
    records = load_records(args, wanted)
    docs = build_documents(
        phase2,
        run_id=args.run_id,
        records=records,
        project_id=args.project_id,
        model=args.model,
        execution=args.execution,
        provider=args.provider,
        machine=args.machine,
    )
    print(
        f"phase2={phase2} run_id={args.run_id} documents={len(docs)} "
        f"rows={len(wanted)} records_found={len(records)}"
    )
    unpublished = sorted({url for url in wanted if url and url not in records})
    if unpublished:
        print(f"  not exported (no source record with content): {len(unpublished)}")
    if not docs:
        print("nothing to export: no finished discourse_analysis rows")
        return 0
    if not args.apply:
        for doc in docs:
            print(
                f"  would export {doc['source_url']} "
                f"(markdown {len(doc['result']['human_readable']['markdown'])} chars, "
                f"fingerprint {doc['generation_fingerprint']})"
            )
        print("dry-run: add --apply to write to the ledger")
        return 0
    collection = mongo_collection(args)
    counts = write_documents(collection, docs)
    print(
        f"wrote: current={counts['current']} superseded={counts['superseded']} skipped={counts['skipped']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
