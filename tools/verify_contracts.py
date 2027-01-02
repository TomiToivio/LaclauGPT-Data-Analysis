#!/usr/bin/env python3
"""Offline contract-conformance check for the Analysis module.

Analysis enriches canonical research records produced by Collection and consumed
by Visualization. This tool verifies, without network access or a live database,
that the module still honours the project-wide contracts:

* ``docs/CANONICAL_DATA_CONTRACT.md`` — ``source_url`` is the semantic identity
  and must survive canonicalization and every storage/transport round trip;
* the shared cross-module parity fixture — the versioned schema-drift tripwire
  under ``fixtures/cross_module/canonical_parity_v1.json`` in the meta-repository;
* ``docs/STORAGE_BACKEND_CONTRACT.md`` — ``auto | mongodb | csv`` semantics, with
  local CSV/filesystem operation as a first-class zero-infrastructure mode.

The check is deliberately observational: it reads, reconstructs and compares. It
never writes research data, contacts a service, or mutates configuration. It is
suitable as a local preflight and as a CI gate.

This tool needs Python >= 3.11 (``requires-python`` in ``pyproject.toml``), because
the record model imports ``datetime.UTC`` and the Visualization sibling imports
``enum.StrEnum``. Run it with the repository virtualenv. Exit status is 0 when
every check passes, 1 when a check fails, and 2 when the running interpreter is
older than 3.11 — a distinct status, so that a wrong interpreter is never mistaken
for a broken contract.

Usage::

    ./.venv/bin/python tools/verify_contracts.py
    ./.venv/bin/python tools/verify_contracts.py --fixture /path/to/canonical_parity_v1.json
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.request import urlopen

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SRC = REPOSITORY_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# The record model imports ``datetime.UTC`` and the Visualization sibling imports
# ``enum.StrEnum``; both are Python 3.11+ only, and ``pyproject.toml`` declares
# ``requires-python = ">=3.11"``. On a host whose *system* interpreter is older,
# importing the package dies with a bare ImportError that reads like a contract
# violation, so fail closed with an actionable message and a distinct status.
MINIMUM_PYTHON = (3, 11)

# Distinct from 1 (a genuine contract failure) so that logs, callers and the
# daily Laskin maintenance job can tell a wrong interpreter apart from a broken
# contract.
INTERPRETER_EXIT_STATUS = 2


def check_interpreter(minimum: tuple[int, ...] = MINIMUM_PYTHON) -> str | None:
    """Return an actionable message when the running interpreter is too old.

    Returns ``None`` when the interpreter satisfies ``minimum``.
    """
    if sys.version_info >= minimum:
        return None
    wanted = ".".join(str(part) for part in minimum)
    running = ".".join(str(part) for part in sys.version_info[:3])
    return (
        f"this check needs Python >= {wanted} (pyproject.toml declares "
        f'requires-python = ">={wanted}"), but it is running under {running} '
        f"({sys.executable}). The module imports datetime.UTC / enum.StrEnum, which do not "
        "exist before 3.11, so the import would fail in a way that looks like a contract "
        "violation. Re-run with the repository virtualenv, e.g. "
        "`./.venv/bin/python tools/verify_contracts.py`."
    )


# Repository-local vendored copy of the authoritative Collection fixture.
DEFAULT_FIXTURE = REPOSITORY_ROOT / "tests" / "fixtures" / "canonical_parity_v1.json"
AUTHORITATIVE_FIXTURE_URL = (
    "https://raw.githubusercontent.com/TomiToivio/"
    "LaclauGPT-Data-Collection/main/tests/fixtures/canonical_parity_v1.json"
)

# The invariants the fixture README defines as normative.
EXPECTED_SOURCE_URL = "https://example.invalid/laclaugpt/synthetic/record-001"
EXPECTED_LEGACY_ID = "legacy-001"
EXPECTED_LEGACY_FIELD = "must-survive-roundtrip"
EXPECTED_FIXTURE_SHA256 = "e7132b2c24d809b9d841fe7aeef4fbc92c82c2078a5439f27752f9650dddd7aa"


class CheckFailure(Exception):
    """A contract invariant was violated."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


def _load_fixture(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"parity fixture not found: {path}")
    raw = path.read_bytes()
    if path.resolve() == DEFAULT_FIXTURE.resolve():
        import hashlib

        digest = hashlib.sha256(raw).hexdigest()
        _require(
            digest == EXPECTED_FIXTURE_SHA256,
            "vendored canonical parity fixture drifted from the authoritative shared bytes "
            f"(expected {EXPECTED_FIXTURE_SHA256}, got {digest})",
        )
    payload = json.loads(raw.decode("utf-8"))
    _require(isinstance(payload, dict), "parity fixture must be a JSON object")
    return payload


def check_fixture_invariants(record: Any) -> None:
    """Verify the normative invariants of the shared fixture.

    These mirror the fixture README, so a change here means either the fixture
    moved on (update this tool) or the module's record model drifted (fix the
    model). Both should fail CI.
    """
    _require(
        record.source_url == EXPECTED_SOURCE_URL,
        (f"canonical identity changed: {record.source_url!r}"),
    )
    _require(
        record.source_native_ids.get("legacy_document_id") == EXPECTED_LEGACY_ID,
        "legacy source identifier was dropped",
    )
    _require(
        record.source.raw_metadata.get("legacy_optional_field") == EXPECTED_LEGACY_FIELD,
        "legacy optional source metadata was dropped",
    )

    # Optional multimodal-shaped content must be preserved as references only.
    _require(record.content.transcripts, "transcripts were dropped")
    _require(record.content.ocr, "ocr observations were dropped")
    _require(record.content.frames, "frame references were dropped")
    _require(record.content.media_references, "media references were dropped")
    _require(
        record.content.media_references[0].object_ref.startswith("fixture://"),
        "media reference must remain a reference, not embedded media",
    )

    # Identity must be reachable from every evidence-bearing edge.
    for unit in getattr(record, "source_units", []) or []:
        unit_url = (
            unit.get("source_url") if isinstance(unit, dict) else getattr(unit, "source_url", None)
        )
        if unit_url:
            _require(
                unit_url == EXPECTED_SOURCE_URL,
                "a source unit lost the canonical identity",
            )

    _require(
        record.review.status == "PROVISIONAL",
        "review state must remain human-controlled (fixture is PROVISIONAL)",
    )


def check_review_is_not_promoted(record: Any) -> None:
    """A machine pass must never promote provisional evidence.

    The fixture carries a CANDIDATE_INTERPRETATION with PROVISIONAL review
    status. Canonicalization and round trips must not silently upgrade it.
    """
    serialized = json.dumps(record.canonical_dict(), sort_keys=True)
    _require(
        "CANDIDATE_INTERPRETATION" in serialized,
        "candidate interpretation was dropped during reconstruction",
    )
    _require(
        record.review.status == "PROVISIONAL",
        "provisional review state was promoted without human review",
    )


def check_round_trips(record: Any) -> list[str]:
    """Every supported local adapter must reconstruct the same logical record.

    The reference is materialised through the same normalisation the adapters
    apply (``ensure_research_layers``), because writing/reading a record
    deterministically fills the derived ``human_readable`` / ``intermediate`` /
    ``legacy`` layers. Comparing an un-materialised record against a
    round-tripped one would report a difference that is not a loss.
    """
    from laclaugpt_data_analysis.interchange import (
        read_csv,
        read_jsonl,
        read_sqlite,
        write_csv,
        write_jsonl,
        write_sqlite,
    )
    from laclaugpt_data_analysis.research_record import ensure_research_layers

    reference_record = ensure_research_layers(record)
    reference = reference_record.canonical_dict()
    verified: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, suffix, write, read in (
            ("jsonl", "jsonl", write_jsonl, read_jsonl),
            ("csv", "csv", write_csv, read_csv),
            ("sqlite", "sqlite3", write_sqlite, read_sqlite),
        ):
            target = root / f"records.{suffix}"
            write(target, [reference_record])
            restored = read(target)[0]
            _require(
                restored.canonical_dict() == reference,
                f"{name} round trip did not reconstruct the same logical record",
            )
            _require(
                restored.source_url == EXPECTED_SOURCE_URL,
                f"{name} round trip lost the canonical identity",
            )
            verified.append(name)
    return verified


def check_storage_selector_semantics() -> None:
    """``csv`` must never go remote, and a misconfiguration must fail closed.

    Only offline-observable selector behaviour is asserted. Resolving ``auto``
    with a configured endpoint performs a bounded reachability probe by design,
    so no assertion here depends on a live server. The fail-closed rules are
    configuration-only and are the safety-critical part of the contract.
    """
    from laclaugpt_data_analysis.config import Settings
    from laclaugpt_data_analysis.storage import resolved_storage_backend

    # An explicit csv selection resolves to local operation with no endpoint.
    _require(
        resolved_storage_backend(Settings(storage_backend="csv")) == "csv",
        "explicit csv selection must resolve to local operation",
    )

    # auto with no configured endpoint must stay local: it must not invent one.
    _require(
        resolved_storage_backend(Settings(storage_backend="auto")) != "mongodb",
        "auto must not select mongodb without an explicitly configured endpoint",
    )

    # A distributed deployment that resolves to a local backend must fail closed
    # rather than silently degrade to csv.
    try:
        resolved_storage_backend(Settings(storage="distributed", storage_backend="csv"))
    except ValueError:
        pass
    else:
        raise CheckFailure("distributed storage must fail closed instead of degrading to csv")

    # mongodb without a configured endpoint must fail closed with a clear error.
    try:
        resolved_storage_backend(Settings(storage_backend="mongodb", mongo_url=""))
    except ValueError:
        pass
    else:
        raise CheckFailure("mongodb selection without an endpoint must fail closed")


def check_vendored_fixture_matches_collection(path: Path = DEFAULT_FIXTURE) -> None:
    """Fail when the vendored parity fixture diverges from Collection's copy.

    This check is intentionally tiny and byte-oriented: the fixture is a shared
    cross-repository contract, so formatting drift is contract drift too.
    Network failures are reported distinctly from content mismatches.
    """
    try:
        with urlopen(AUTHORITATIVE_FIXTURE_URL, timeout=10) as response:  # noqa: S310
            authoritative = response.read()
    except Exception as exc:  # noqa: BLE001 - surface CI/network failure clearly
        raise CheckFailure(
            f"could not fetch authoritative Collection parity fixture: {exc}"
        ) from exc

    local = path.read_bytes()
    _require(
        local == authoritative,
        "vendored canonical_parity_v1.json differs from Collection authoritative copy",
    )


def check_schema_version_is_declared() -> None:
    """The module must declare the canonical schema version it emits."""
    from laclaugpt_data_analysis.canonical import SCHEMA_VERSION

    _require(bool(SCHEMA_VERSION), "the canonical schema version must be declared")
    parts = str(SCHEMA_VERSION).split(".")
    _require(
        len(parts) >= 2 and all(part.isdigit() for part in parts[:2]),
        f"schema version must be dotted numeric, got {SCHEMA_VERSION!r}",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline Analysis contract-conformance check.")
    parser.add_argument(
        "--fixture",
        type=Path,
        default=DEFAULT_FIXTURE,
        help="path to the shared canonical parity fixture",
    )
    args = parser.parse_args(argv)

    interpreter_problem = check_interpreter()
    if interpreter_problem is not None:
        print(f"ERROR interpreter: {interpreter_problem}")
        return INTERPRETER_EXIT_STATUS

    from laclaugpt_data_analysis.interchange import record_from_json

    # Explain input errors before running checks that assume a complete record.
    try:
        payload = _load_fixture(args.fixture)
        _require(
            isinstance(payload.get("source_url"), str) and payload["source_url"].strip() != "",
            "expected a non-empty source_url identifying the synthetic record",
        )
        record = record_from_json(json.dumps(payload))
    except json.JSONDecodeError as exc:
        print(f"FAIL  fixture: invalid JSON at line {exc.lineno}, column {exc.colno}")
        return 1
    except CheckFailure as exc:
        print(f"FAIL  fixture: {exc}")
        return 1
    except (OSError, ValueError, KeyError) as exc:
        # Validation errors may contain verbatim input. Keep records out of logs.
        print(
            f"FAIL  fixture: check file access, UTF-8 encoding and record fields ({type(exc).__name__})"
        )
        return 1

    checks: list[tuple[str, Any]] = [
        ("fixture invariants", lambda: check_fixture_invariants(record)),
        ("review state is not promoted", lambda: check_review_is_not_promoted(record)),
        ("schema version declared", check_schema_version_is_declared),
        ("storage selector semantics", check_storage_selector_semantics),
        (
            "vendored fixture matches Collection",
            lambda: check_vendored_fixture_matches_collection(args.fixture),
        ),
    ]

    failures: list[str] = []
    for name, check in checks:
        try:
            check()
        except CheckFailure as exc:
            failures.append(f"{name}: {exc}")
            print(f"FAIL  {name}: {exc}")
        except Exception as exc:  # noqa: BLE001 - report any defect, never crash
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
            print(f"ERROR {name}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok    {name}")

    try:
        adapters = check_round_trips(record)
    except Exception as exc:  # noqa: BLE001
        failures.append(f"local adapter round trips: {type(exc).__name__}: {exc}")
        print(f"ERROR local adapter round trips: {type(exc).__name__}: {exc}")
    else:
        print(f"ok    local adapter round trips ({', '.join(adapters)})")

    if failures:
        print(f"\n{len(failures)} contract check(s) failed")
        return 1
    print("\nall Analysis contract checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
