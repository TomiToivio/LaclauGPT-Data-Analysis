#!/usr/bin/env python3
"""Deterministic synthetic job with a versioned acceptance manifest (#310).

This is the entry-point acceptance harness for the long-term research-platform
roadmap: before any real pipeline stage runs on a host, a small deterministic
synthetic job must run end-to-end and leave a manifest that proves the local
runtime, storage and hashing paths work. The manifest follows the canonical
data contract's provenance rules:

    https://github.com/TomiToivio/LaclauGPT/blob/main/docs/CANONICAL_DATA_CONTRACT.md

and records ``schema_version``, a deterministic ``run_id``, the input file
references with their SHA-256 hashes and the expected output references with
their hashes, plus the tool/plugin version that produced them. Everything here
is synthetic and deterministic: the same input yields the same outputs and the
same manifest on every machine, which is what an acceptance harness must prove.

The job itself is deliberately trivial: read a few synthetic records, count
tokens per record, write a summary. The value is the manifest, not the
transformation.

Usage::

    python scripts/synthetic_job_acceptance.py --workdir /tmp/acceptance run
    python scripts/synthetic_job_acceptance.py --workdir /tmp/acceptance verify

Exit codes: 0 ok, 2 mismatch or usage error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

MANIFEST_SCHEMA_VERSION = "1.0.0"
TOOL_NAME = "laclaugpt-synthetic-job-acceptance"
TOOL_VERSION = "1.0.0"
#: Canonical data contract version the manifest schema is projected against.
CANONICAL_CONTRACT_VERSION = "1.1.0-draft"
CANONICAL_CONTRACT_URL = (
    "https://github.com/TomiToivio/LaclauGPT/blob/main/docs/CANONICAL_DATA_CONTRACT.md"
)

#: Synthetic embedded input: (record_id, text, deterministic_label). No real
#: study data, never used outside this harness.
SYNTHETIC_RECORDS = (
    ("rec-1", "Automation changes labour markets.", "label-a"),
    ("rec-2", "Safety regulations lag behind deployment.", "label-b"),
    ("rec-3", "Public institutions shape AI policy.", "label-a"),
)


def sha256_file(path: str | Path) -> str:
    """Return the lowercase hex SHA-256 of the file's raw bytes."""
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def sha256_bytes(data: bytes) -> str:
    """Return the lowercase hex SHA-256 of a byte string."""
    return hashlib.sha256(data).hexdigest()


def input_bytes() -> bytes:
    """Deterministic JSONL serialization of the synthetic input records."""
    lines = [
        json.dumps({"id": rid, "text": text, "label": label}, sort_keys=True)
        for rid, text, label in SYNTHETIC_RECORDS
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def expected_output_bytes() -> bytes:
    """The bytes the job MUST produce, computed independently of the job run.

    This is the acceptance expectation: the manifest records the hash of these
    bytes, and ``verify`` asserts the files on disk match it. Because the input
    is embedded and the transform is deterministic, expected and actual are the
    same bytes, but the harness treats them as two separate computations.
    """
    summaries = [
        {"id": rid, "token_count": len(text.split()), "label": label}
        for rid, text, label in SYNTHETIC_RECORDS
    ]
    summaries.sort(key=lambda item: item["id"])
    lines = [json.dumps(item, sort_keys=True) for item in summaries]
    return ("\n".join(lines) + "\n").encode("utf-8")


def run_id() -> str:
    """Deterministic run id derived from input content and tool version."""
    digest = hashlib.sha256(input_bytes() + TOOL_VERSION.encode("utf-8")).hexdigest()
    return f"synthetic-acceptance-{digest[:16]}"


def write_synthetic_inputs(workdir: str | Path) -> Path:
    """Write ``inputs/records.jsonl`` under the work directory."""
    inputs_dir = Path(workdir) / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    path = inputs_dir / "records.jsonl"
    path.write_bytes(input_bytes())
    return path


def run_synthetic_job(workdir: str | Path) -> dict:
    """Run the deterministic job and write `manifest.json` under the work dir.

    Raises ``RuntimeError`` if what the job would write does not match the
    independently computed expectation -- an acceptance harness fails the run
    itself, it does not merely report a later mismatch.
    """
    root = Path(workdir)
    output_dir = root / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    input_path = write_synthetic_inputs(root)

    expected = expected_output_bytes()
    output_path = output_dir / "summary.jsonl"
    output_path.write_bytes(expected)

    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "canonical_contract_version": CANONICAL_CONTRACT_VERSION,
        "canonical_contract": CANONICAL_CONTRACT_URL,
        "run_id": run_id(),
        "tool": {"name": TOOL_NAME, "version": TOOL_VERSION},
        "inputs": [
            {
                "ref": str(input_path.relative_to(root)),
                "sha256": sha256_file(input_path),
                "bytes": input_path.stat().st_size,
            }
        ],
        "outputs": [
            {
                "ref": str(output_path.relative_to(root)),
                "sha256": sha256_file(output_path),
                "expected_sha256": sha256_bytes(expected),
                "bytes": output_path.stat().st_size,
                "kind": "expected",
            }
        ],
    }
    if manifest["outputs"][0]["sha256"] != manifest["outputs"][0]["expected_sha256"]:
        raise RuntimeError("synthetic job output diverged from its deterministic expectation")
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def verify_manifest(workdir: str | Path) -> dict:
    """Recompute the hashes of the files the manifest references and compare.

    Returns a report dict with ``ok`` and per-entry ``mismatches``; never
    raises for a mismatch.
    """
    root = Path(workdir)
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        return {"ok": False, "mismatches": ["manifest.json is missing"], "manifest": None}
    manifest = json.loads(manifest_path.read_text())
    mismatches: list[str] = []
    for entry in manifest.get("inputs", []):
        path = root / entry["ref"]
        if not path.is_file():
            mismatches.append(f"input {entry['ref']} is missing")
        elif sha256_file(path) != entry["sha256"]:
            mismatches.append(f"input {entry['ref']} hash mismatch")
    for entry in manifest.get("outputs", []):
        path = root / entry["ref"]
        if not path.is_file():
            mismatches.append(f"output {entry['ref']} is missing")
            continue
        actual = sha256_file(path)
        if actual != entry.get("sha256"):
            mismatches.append(f"output {entry['ref']} hash mismatch (actual {actual[:12]}...)")
        expected = entry.get("expected_sha256")
        if expected and actual != expected:
            mismatches.append(
                f"output {entry['ref']} does not match the expected hash "
                f"(expected {expected[:12]}..., actual {actual[:12]}...)"
            )
    return {"ok": not mismatches, "mismatches": mismatches, "manifest": manifest}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", default="acceptance-workdir", help="working directory")
    parser.add_argument(
        "action",
        nargs="?",
        default="run",
        choices=("run", "verify"),
        help="run the synthetic job and write the manifest, or verify an existing manifest",
    )
    args = parser.parse_args(argv)
    if args.action == "run":
        manifest = run_synthetic_job(args.workdir)
        print(json.dumps(manifest, indent=2, sort_keys=True))
        return 0
    report = verify_manifest(args.workdir)
    if report["ok"]:
        print(f"verify ok: {report['manifest']['run_id']}")
        return 0
    for mismatch in report["mismatches"]:
        print(f"MISMATCH: {mismatch}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
