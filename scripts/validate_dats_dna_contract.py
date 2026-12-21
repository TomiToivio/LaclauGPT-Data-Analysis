#!/usr/bin/env python3
"""Validate DATS annotation and DNA statement fixtures against the canonical data contract.

Backlog item from the long-term research-platform roadmap: before external
interchange formats (DATS annotations, DNA statements) can flow into the
canonical LaclauGPT record, every field of the external format must be mapped
onto a canonical field -- natively where a 1:1 canonical home exists, or as a
documented projection where the canonical record only has an equivalent. A field
that has no mapping is a silent data loss and must be reported, never ignored.

The canonical contract is the project-wide specification:

    https://github.com/TomiToivio/LaclauGPT/blob/main/docs/CANONICAL_DATA_CONTRACT.md

This validator reads one DATS-style annotation (JSON) and one DNA statement
(CSV), maps every field onto canonical record paths, and writes:

* a machine-readable field-loss report (JSON), and
* a human-readable summary (Markdown)

distinguishing NATIVE fields (value lands on a canonical field unchanged) from
PROJECTED fields (value is carried into the canonical record under a documented
projected path -- the field has no literal 1:1 home, but the information is not
lost). If any input field has no mapping at all it is reported as LOST and the
validator exits with code 2: a native field of the external format must never be
silently dropped when external data enters the canonical record.

Both fixtures describe the same synthetic source (a single ``source_url``), so
their projections compose into one canonical record: the DATS annotation maps
to analysis object 0 (the coded span) and the DNA statement maps to analysis
object 1 (the actor-concept claim), mirroring how the contract's
``analysis.analysis_objects`` coexist on one record.

All fixtures are synthetic; the validator never reads or writes study data.

Usage::

    python scripts/validate_dats_dna_contract.py \
        --dats tests/fixtures/dats_annotation_v1.json \
        --dna tests/fixtures/dna_statement_v1.csv \
        --output-dir /tmp/contract-report

Exit codes: 0 no field loss, 2 any field is LOST or a usage error occurred.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

CANONICAL_CONTRACT_URL = (
    "https://github.com/TomiToivio/LaclauGPT/blob/main/docs/CANONICAL_DATA_CONTRACT.md"
)
#: The canonical contract version this validator is written against.
CONTRACT_SCHEMA_VERSION = "1.1.0-draft"


def _path_set(record: dict[str, Any], path: str, value: Any) -> None:
    """Set ``value`` at a dotted ``path`` inside ``record``, creating containers.

    A component like ``key`` addresses a dict key; ``key[0]`` first descends
    into the ``key`` list and then addresses index ``0`` of it. Lists are
    created and grown on demand, and every list element accessed by index is a
    dict (``record.analysis[0].label``). Intermediate containers are created
    lazily so a sparse mapping can build a full canonical record.
    """
    parts = path.split(".")
    current: Any = record
    for index, part in enumerate(parts):
        if "[" in part:
            stem = part[: part.index("[")]
            tail = part[part.index("[") :]
            if not (tail.startswith("[") and tail.endswith("]")):
                raise ValueError(f"malformed indexed path part: {part!r}")
            list_index = int(tail[1:-1])
            if stem:
                if stem not in current or not isinstance(current[stem], list):
                    current[stem] = []
                current = current[stem]
            if index == len(parts) - 1:
                while len(current) <= list_index:
                    current.append(None)
                current[list_index] = value
            else:
                while len(current) <= list_index:
                    current.append({})
                current = current[list_index]
            continue
        if index == len(parts) - 1:
            current[part] = value
        elif part not in current or not isinstance(current[part], dict):
            current[part] = {}
            current = current[part]
        else:
            current = current[part]


def _canonical_skeleton(source_url: str) -> dict[str, Any]:
    """Start a canonical record with the required core fields of the contract."""
    return {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "source_url": source_url,
        "source_native_ids": {},
        "source": {},
        "content": {},
        "source_units": [],
        "evidence": [],
        "analysis": {"analysis_objects": [], "actors": []},
        "provenance": [],
        "review": {},
    }


def load_dats_annotation(path: str | Path) -> dict[str, Any]:
    """Load a DATS-style annotation (JSON object). Nothing but parsing here."""
    with Path(path).open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("DATS annotation fixture must be a JSON object")
    return payload


def load_dna_statement(path: str | Path) -> dict[str, str]:
    """Load a DNA statement (single-row CSV with header)."""
    with Path(path).open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 1:
        raise ValueError(f"DNA statement fixture must contain exactly one row, found {len(rows)}")
    return rows[0]


#: Mapping tables: input field name -> (canonical dotted path, NATIVE or PROJECTED).
#:
#: * NATIVE: the value belongs on that canonical field without semantic change.
#: * PROJECTED: the value has no literal canonical home but is carried into the
#:   record at a documented equivalent path. Information is preserved either way;
#:   a field missing from the table entirely would be LOST.
#:
#: ``analysis.analysis_objects[$]`` is resolved per source: the DATS annotation
#: maps to analysis object 0, the DNA statement to analysis object 1, so the two
#: projections coexist on one canonical record instead of clobbering each other.
DATS_ANNOTATION_MAP: dict[str, tuple[str, str]] = {
    "id": ("source_native_ids.dats_annotation_id", "PROJECTED"),
    "document_id": ("source_native_ids.dats_document_id", "PROJECTED"),
    "source_url": ("source_url", "NATIVE"),
    "code_name": ("analysis.analysis_objects[$].label", "PROJECTED"),
    "code_description": ("analysis.analysis_objects[$].metadata.code_description", "PROJECTED"),
    "text": ("source_units[0].text", "PROJECTED"),
    "text_begin_char": ("source_units[0].text_start", "PROJECTED"),
    "text_end_char": ("source_units[0].text_end", "PROJECTED"),
    "user_email": ("provenance[0].metadata.coder", "PROJECTED"),
    "applied_at": ("provenance[0].created_at", "NATIVE"),
    "review_status": ("analysis.analysis_objects[$].review_status", "PROJECTED"),
}

DNA_STATEMENT_MAP: dict[str, tuple[str, str]] = {
    "statement_id": ("source_native_ids.dna_statement_id", "PROJECTED"),
    "actor_id": ("analysis.analysis_objects[$].metadata.actor_id", "PROJECTED"),
    "actor_label": ("analysis.analysis_objects[$].metadata.actor_label", "PROJECTED"),
    "concept_id": ("analysis.analysis_objects[$].metadata.concept_id", "PROJECTED"),
    "concept_label": ("analysis.analysis_objects[$].label", "PROJECTED"),
    "qualifier": ("analysis.analysis_objects[$].metadata.qualifier", "PROJECTED"),
    "source_url": ("source_url", "NATIVE"),
    "document_id": ("source_native_ids.dna_document_id", "PROJECTED"),
    "evidence_id": ("evidence[0].evidence_id", "PROJECTED"),
    "evidence_text": ("evidence[0].metadata.evidence_text", "PROJECTED"),
    "timestamp": ("source.created_at", "NATIVE"),
    "actor_attributes": ("source.raw_metadata.actor_attributes", "PROJECTED"),
    "document_attributes": ("source.raw_metadata.document_attributes", "PROJECTED"),
    "producer_type": ("provenance[1].metadata.producer_type", "PROJECTED"),
    "producer_id": ("provenance[1].metadata.producer_id", "PROJECTED"),
    "confidence": ("analysis.analysis_objects[$].metadata.confidence", "PROJECTED"),
    "review_status": ("analysis.analysis_objects[$].review_status", "PROJECTED"),
}


def _coerce(value: str) -> Any:
    """Best-effort typed coercion for flat CSV values (numbers and JSON payloads).

    CSV transports everything as text; ``actor_attributes`` and
    ``document_attributes`` are JSON blobs in the synthetic fixture. Parse them
    so the canonical record holds structured values, not quoted strings.
    """
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        return value
    lowered = stripped.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    try:
        return int(stripped)
    except ValueError:
        pass
    try:
        return float(stripped)
    except ValueError:
        pass
    if stripped.startswith(("{", "[")):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return value
    return value


def build_mapping(
    inputs: dict[str, Any],
    mapping: dict[str, tuple[str, str]],
    record: dict[str, Any],
    object_index: int,
) -> list[dict[str, Any]]:
    """Project ``inputs`` onto an existing canonical ``record`` via ``mapping``.

    ``object_index`` resolves the ``analysis.analysis_objects[$]`` placeholder
    in the mapping table. Returns the per-field report; ``record`` is mutated
    in place. Every input field must appear in the mapping table -- a field
    that does not shows up in the report with kind ``LOST`` and is not written
    into the record (the caller decides whether that is acceptable; this
    validator treats any LOST field as failure).
    """
    if len(inputs) == 0:
        raise ValueError("cannot map an empty input")
    source_url = inputs.get("source_url")
    if not isinstance(source_url, str) or not source_url:
        raise ValueError("input must carry a non-empty source_url (canonical identity)")
    if record["source_url"] != source_url:
        raise ValueError(
            "input source_url diverges from the record's canonical identity "
            f"(record {record['source_url']!r}, input {source_url!r})"
        )
    report: list[dict[str, Any]] = []
    for field, value in inputs.items():
        mapped = mapping.get(field)
        if mapped is None:
            report.append({"field": field, "kind": "LOST", "target": None})
            continue
        target, kind = mapped
        resolved = target.replace("$", str(object_index))
        _path_set(record, resolved, _coerce(value) if isinstance(value, str) else value)
        report.append({"field": field, "kind": kind, "target": resolved})
    return report


def validate(
    dats_path: str | Path,
    dna_path: str | Path,
) -> dict[str, Any]:
    """Validate one DATS annotation and one DNA statement against the contract."""
    dats = load_dats_annotation(dats_path)
    dna = load_dna_statement(dna_path)

    # Both fixtures must reference the same synthetic source so the projections
    # compose into one canonical record; if they diverge, fail loudly.
    if dats.get("source_url") != dna.get("source_url"):
        raise ValueError(
            "DATS annotation and DNA statement must reference the same source_url "
            f"(got {dats.get('source_url')!r} and {dna.get('source_url')!r})"
        )

    record: dict[str, Any] = _canonical_skeleton(dats["source_url"])
    dats_report = build_mapping(dats, DATS_ANNOTATION_MAP, record, object_index=0)
    dna_report = build_mapping(dna, DNA_STATEMENT_MAP, record, object_index=1)

    # Ground the two analysis objects with explicit epistemic types. The DATS
    # annotation is a source-bound coded span; the DNA statement is the actor-
    # concept claim derived from the same synthetic record.
    analysis_objects = record["analysis"]["analysis_objects"]
    analysis_objects[0]["object_id"] = "obj-dats-1"
    analysis_objects[0]["object_type"] = "observation"
    analysis_objects[0]["epistemic_type"] = "SOURCE_OBSERVATION"
    analysis_objects[1]["object_id"] = dna.get("statement_id") or "obj-dna-1"
    analysis_objects[1]["object_type"] = "proposition"
    analysis_objects[1]["epistemic_type"] = "SOURCE_OBSERVATION"

    # Ground the DNA statement's actor in the same record.
    record["analysis"]["actors"].append(
        {"label": dna.get("actor_label"), "actor_id": dna.get("actor_id")}
    )

    reports = [*dats_report, *dna_report]
    lost = [entry for entry in reports if entry["kind"] == "LOST"]
    counts = {
        "native": sum(1 for entry in reports if entry["kind"] == "NATIVE"),
        "projected": sum(1 for entry in reports if entry["kind"] == "PROJECTED"),
        "lost": len(lost),
        "total": len(reports),
    }
    return {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "canonical_contract": CANONICAL_CONTRACT_URL,
        "sources": {
            "dats_annotation": {"fields": dats_report, "counts": _source_counts(dats_report)},
            "dna_statement": {"fields": dna_report, "counts": _source_counts(dna_report)},
        },
        "counts": counts,
        "field_loss": lost,
        "canonical_record": record,
    }


def _source_counts(report: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "native": sum(1 for entry in report if entry["kind"] == "NATIVE"),
        "projected": sum(1 for entry in report if entry["kind"] == "PROJECTED"),
        "lost": sum(1 for entry in report if entry["kind"] == "LOST"),
    }


def _field_cells(entry: dict[str, Any]) -> str:
    target = entry.get("target") or "—"
    if entry["kind"] == "LOST":
        return f"| {entry['field']} | **LOST** | — |"
    return f"| {entry['field']} | {entry['kind']} | `{target}` |"


def markdown_summary(report: dict[str, Any]) -> str:
    """Render the field-loss report as a Markdown summary with NATIVE/PROJECTED distinction."""
    rows: list[str] = []
    for source, section in report["sources"].items():
        rows.append(f"### {source}")
        rows.append("")
        rows.append("| field | kind | canonical target |")
        rows.append("|---|---|---|")
        rows.extend(_field_cells(entry) for entry in section["fields"])
        c = section["counts"]
        rows.append(
            f"\nNATIVE {c['native']} · PROJECTED {c['projected']} · "
            f"LOST {c['lost']} (total {c['native'] + c['projected'] + c['lost']})"
        )
        rows.append("")
    rows.append("## Totals")
    rows.append(f"- NATIVE: {report['counts']['native']}")
    rows.append(f"- PROJECTED: {report['counts']['projected']}")
    rows.append(f"- LOST: {report['counts']['lost']}")
    rows.append(f"- Total fields: {report['counts']['total']}")
    rows.append("")
    rows.append(
        "No NATIVE field is silently dropped: every field either lands on a canonical field "
        "(NATIVE), is carried into the record under a documented projected path (PROJECTED), "
        "or is explicitly reported above (LOST)."
    )
    rows.append("")
    rows.append(f"Canonical contract: {CANONICAL_CONTRACT_URL}")
    return "\n".join(rows)


def write_reports(report: dict[str, Any], output_dir: str | Path) -> tuple[Path, Path]:
    """Write the JSON and Markdown reports into ``output_dir``; return both paths."""
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "field_loss_report.json"
    md_path = directory / "field_loss_report.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(markdown_summary(report), encoding="utf-8")
    return json_path, md_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dats", required=True, help="path to the DATS annotation JSON fixture")
    parser.add_argument("--dna", required=True, help="path to the DNA statement CSV fixture")
    parser.add_argument("--output-dir", default="contract-report", help="report output directory")
    args = parser.parse_args(argv)
    try:
        report = validate(args.dats, args.dna)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"validation failed: {exc}", file=sys.stderr)
        return 2
    json_path, md_path = write_reports(report, args.output_dir)
    summary = report["counts"]
    print(
        f"fields: {summary['total']} total, {summary['native']} NATIVE, "
        f"{summary['projected']} PROJECTED, {summary['lost']} LOST "
        f"(json {json_path}, markdown {md_path})"
    )
    return 2 if summary["lost"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
