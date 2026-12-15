"""Lossless EP24 compatibility: read a legacy record into the core, and give it back unchanged (#359).

The acceptance criterion for EP24 compatibility is not "the old data parses". It is **"the old data comes back
exactly as it left"** — same keys, values, types, nulls, unknown fields and encoding. A parser that reads
EP24 and an exporter that writes something merely equivalent has already lost the historical record, and no
later test can recover it.

Hence one rule, from which everything here follows:

* **The legacy payload is carried, not normalised.** `to_core` moves every key into a `legacy` mapping by
  reference-free copy and adds nothing to it. It does not rename, coerce, fill, drop or reorder anything.
  Renaming `author` to `actor` is a *finding of the analysis*, never a fact of the export.
* **The core may add assertions; it may not rewrite the source.** Additional, namespaced assertions are
  allowed — that is how the layers above capture work — and they are simply not written back into the legacy
  columns. An export is the historical payload, not the union of everything now known.
* **Differences are reported with a path.** `verify_roundtrip` names the first key where the two mappings part
  company, so a reviewer can look at the field instead of re-reading a diff.
* **Types are part of the value.** `1`, `1.0` and `True` compare equal in Python and are three different
  historical facts. The comparison here checks type identity before equality, because an EP24 archive that
  silently turns a count into a float has lost information while passing `==`.

Nothing here is wired into the live pipeline, opens no file, calls no model and touches no record.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

#: Version of the round-trip envelope itself, not of the legacy data.
SCHEMA_VERSION = "ep24-legacy-roundtrip/1"

#: The profile an envelope declares so a reader never has to guess its origin.
PROFILE = "ep24-legacy"

#: Keys the envelope owns. A legacy record may not supply them, because the envelope would then be ambiguous.
RESERVED = frozenset({"schema", "profile", "source_id", "legacy", "assertions"})

DIFF_MISSING = "<missing>"


class RoundTripError(ValueError):
    """A record cannot be carried through the envelope without changing it."""


def _require_mapping(record: Any, *, what: str) -> Mapping[str, Any]:
    if not isinstance(record, Mapping):
        raise RoundTripError(f"{what} must be a mapping, got {type(record).__name__}")
    return record


def to_core(record: Mapping[str, Any], *, source_id: str) -> dict[str, Any]:
    """Wrap a legacy EP24 record in a core envelope, leaving its payload untouched.

    The payload is deep-copied so a later mutation of either side cannot reach the other: the envelope is a
    record of what was read, not a live view of a database row.

    Raises ``RoundTripError`` if the record is empty (an empty envelope would round-trip successfully while
    proving nothing) or if it supplies one of the envelope's own keys.
    """
    record = _require_mapping(record, what="legacy record")
    if not isinstance(source_id, str) or not source_id.strip():
        raise RoundTripError("source_id must be a non-empty string")
    if not record:
        raise RoundTripError(
            "legacy record is empty; refusing to build an envelope that proves nothing"
        )
    clash = RESERVED.intersection(record)
    if clash:
        raise RoundTripError(
            "legacy record supplies envelope key(s) "
            + ", ".join(sorted(clash))
            + "; rename them in the source or the envelope becomes ambiguous"
        )
    return {
        "schema": SCHEMA_VERSION,
        "profile": PROFILE,
        "source_id": source_id,
        "assertions": [],
        "legacy": copy.deepcopy(dict(record)),
    }


def to_legacy(envelope: Mapping[str, Any]) -> dict[str, Any]:
    """Return the historical payload exactly as it was carried, without the core's later assertions."""
    envelope = _require_mapping(envelope, what="envelope")
    payload = envelope.get("legacy")
    if payload is None:
        raise RoundTripError("envelope carries no 'legacy' payload; nothing to export")
    if not isinstance(payload, Mapping):
        raise RoundTripError(
            f"envelope 'legacy' payload must be a mapping, got {type(payload).__name__}"
        )
    return copy.deepcopy(dict(payload))


def _first_difference(left: Any, right: Any, path: str = "") -> str | None:
    """Name the first place two values differ, as a dotted path, or ``None``.

    Type identity is checked before equality: ``1 == True`` and ``1 == 1.0`` are true in Python, and treating
    them as equal is how an archive loses a boolean or an integer without any test noticing.
    """
    if type(left) is not type(right):
        return f"{path or '<root>'}: type {type(left).__name__} became {type(right).__name__}"
    if isinstance(left, Mapping):
        for key in left:
            if key not in right:
                return f"{path}.{key}: missing after round trip"
            found = _first_difference(left[key], right[key], f"{path}.{key}" if path else str(key))
            if found:
                return found
        for key in right:
            if key not in left:
                return f"{path}.{key}: appeared during round trip"
        return None
    if isinstance(left, list):
        if len(left) != len(right):
            return f"{path}: length {len(left)} became {len(right)}"
        for index, (a, b) in enumerate(zip(left, right, strict=True)):
            found = _first_difference(a, b, f"{path}[{index}]")
            if found:
                return found
        return None
    if left != right:
        return f"{path or '<root>'}: {left!r} became {right!r}"
    return None


def verify_roundtrip(record: Mapping[str, Any], *, source_id: str = "verification") -> None:
    """Export what ``to_core`` carries and refuse unless it is identical to the input.

    This is the assertion the acceptance criterion asks for, in the place a caller can actually run it against
    a real record: a failure names the field that changed instead of reporting "round trip failed".
    """
    record = _require_mapping(record, what="legacy record")
    exported = to_legacy(to_core(record, source_id=source_id))
    difference = _first_difference(dict(record), exported)
    if difference is not None:
        raise RoundTripError(f"lossy round trip: {difference}")
