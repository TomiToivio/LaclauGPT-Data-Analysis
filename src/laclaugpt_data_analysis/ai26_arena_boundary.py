"""AI26 arena metadata and the publication-side privacy boundary (#772).

Collection and Analysis use the same arena contract, but Analysis must not turn
that contract into a person-level label.  This module is deliberately small and
pure: it reads the *declared* arena metadata, preserves the existing scalar
``arena`` field, accepts an evidenced ``arenas`` overlap, and produces a
public projection that withholds identifying material for ordinary and unknown
roles.

The full canonical record — exact ``source_url``, author metadata, text and
evidence quotations — stays in the restricted analysis store.  The public
projection is an aggregate-safe view, not a replacement record.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

CANONICAL_ARENAS = ("elites", "grassroots", "parliamentary")
LEGACY_ARENA_ALIASES = {"elite": "elites"}
UNKNOWN_ARENA = "unknown"

#: These are the contract's restricted roles.  ``unknown`` fails closed: an
#: unassigned role is never treated as public just because it is unassigned.
RESTRICTED_ARENAS = frozenset({"grassroots", UNKNOWN_ARENA})

#: A public official may be named, but only when the producer supplied an
#: explicit public-role basis.  A bare username or a platform badge is not one.
PUBLIC_ROLE_VALUES = frozenset(
    {"public", "public_role", "public_role_only", "official", "institutional"}
)

_ARENA_SOURCES = (
    ("arena",),
    ("arenas",),
    ("arena_ids",),
    ("source", "arena"),
    ("source", "arenas"),
    ("source", "raw_metadata", "arena"),
    ("source", "raw_metadata", "arenas"),
    ("legacy", "collection_routing", "arena"),
    ("legacy", "collection_routing", "arenas"),
)


def _mapping(value: Any) -> dict[str, Any]:
    """Return a plain dict without mutating the caller's record."""
    if isinstance(value, Mapping):
        return copy.deepcopy(dict(value))
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        try:
            dumped = dump(mode="json")
        except TypeError:  # pragma: no cover - older pydantic models
            dumped = dump()
        if isinstance(dumped, Mapping):
            return copy.deepcopy(dict(dumped))
    return {}


def _get(mapping: Mapping[str, Any], path: Sequence[str]) -> Any:
    current: Any = mapping
    for key in path:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    return current


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, Sequence) and not isinstance(value, bytes | bytearray):
        return [
            str(item)
            for item in value
            if isinstance(item, str | int) and not isinstance(item, bool)
        ]
    return []


def normalise_arena(value: Any) -> str | None:
    """Normalise one declared arena id without inventing a role.

    ``elite`` is the Collection 1.x spelling; ``elites`` is the arena contract
    spelling.  Any other non-empty value is treated as ``unknown`` so a typo or
    a new downstream label cannot silently become a public identity.
    """
    text = str(value or "").strip().casefold()
    if not text:
        return None
    text = LEGACY_ARENA_ALIASES.get(text, text)
    if text in CANONICAL_ARENAS:
        return text
    return UNKNOWN_ARENA


def arena_ids(record: Mapping[str, Any] | Any) -> tuple[str, ...]:
    """All declared arenas, keeping scalar compatibility and overlap.

    The scalar ``arena`` field is read first, so existing records are unchanged.
    An explicit ``arenas`` list (Collection 1.1/1.2 and the shared fixture) is
    allowed for a genuinely evidenced overlap.  A blank or unrecognised value
    yields ``unknown``, which the privacy boundary treats as restricted.
    """
    data = _mapping(record)
    found: list[str] = []
    for path in _ARENA_SOURCES:
        for raw in _strings(_get(data, path)):
            arena = normalise_arena(raw)
            if arena and arena not in found:
                found.append(arena)
    return tuple(found) or (UNKNOWN_ARENA,)


def has_evidenced_overlap(record: Mapping[str, Any] | Any) -> bool:
    """True when the record declares more than one arena.

    Overlap is metadata, not a licence to count the same actor in several arenas
    without the study's weighting decision.  The caller still has to choose the
    aggregate treatment; this helper only reports the declaration.
    """
    return len(arena_ids(record)) > 1


def public_role_evidence(record: Mapping[str, Any] | Any) -> bool:
    """Whether the producer supplied an explicit, evidenced public role.

    Accepted shapes::

        {"public_identity": "public_role_only", "role_evidence": ["official profile"]}
        {"public_role": {"role": "official", "evidence": ["party register"]}}

    ``public_identity`` without evidence is not enough: that is exactly the
    assertion the boundary is meant to stop.
    """
    data = _mapping(record)
    # A role assignment is the producer's basis; `public_identity` alone is
    # only a display preference and is not enough.
    declared_role = data.get("role")
    public_role = data.get("public_role")
    identity = data.get("public_identity")
    evidence = data.get("role_evidence", data.get("public_role_evidence"))
    if isinstance(public_role, Mapping):
        evidence = public_role.get("evidence", evidence)
        public_role = public_role.get("role", public_role.get("value"))
    role_text = str(declared_role or "").strip().casefold()
    if role_text in PUBLIC_ROLE_VALUES:
        return True
    role_text = str(public_role or "").strip().casefold()
    if role_text in PUBLIC_ROLE_VALUES and evidence:
        return True
    # A public-identity policy is not evidence by itself; it needs an explicit
    # role basis or a separate evidence list.
    identity_text = str(identity or "").strip().casefold()
    if identity_text in PUBLIC_ROLE_VALUES and not evidence:
        return False
    if isinstance(evidence, bool):
        return evidence
    if isinstance(evidence, str):
        return bool(evidence.strip())
    if isinstance(evidence, Sequence) and not isinstance(evidence, bytes | bytearray):
        return any(str(item).strip() for item in evidence)
    return bool(evidence)


def privacy_reason(record: Mapping[str, Any] | Any) -> str | None:
    """Return a withholding reason, or ``None`` for an evidenced public role."""
    arenas = set(arena_ids(record))
    if arenas == {UNKNOWN_ARENA}:
        return "unknown_role"
    if arenas & RESTRICTED_ARENAS and not public_role_evidence(record):
        return "ordinary_or_unknown_role"
    return None


def source_reference(record: Mapping[str, Any] | Any) -> str:
    """Stable pseudonymous reference for public views.

    The canonical ``source_url`` remains in the restricted record.  The public
    side gets a digest, which is stable enough to join aggregate tables without
    making the source searchable.
    """
    data = _mapping(record)
    canonical = str(data.get("source_url") or "").strip()
    if not canonical:
        canonical = json.dumps(
            {
                "source": data.get("source") or {},
                "source_native_ids": data.get("source_native_ids") or {},
            },
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def public_projection(record: Mapping[str, Any] | Any) -> dict[str, Any]:
    """Return an aggregate-safe view of one analysis record.

    For an evidenced public role the record is returned with its canonical
    identity intact.  For an ordinary or unknown role the projection contains
    only a pseudonymous reference, arena metadata, analysis status and the
    withholding reason: no ``source_url``, handle, title, text, quotation or
    nested evidence is copied.  The restricted record is never mutated.
    """
    data = _mapping(record)
    reason = privacy_reason(data)
    if reason is None:
        data["privacy"] = {
            "classification": "public_role",
            "identity": "retained",
            "reason": None,
        }
        return data

    analysis_value = data.get("analysis")
    analysis: Mapping[str, Any] = analysis_value if isinstance(analysis_value, Mapping) else {}
    review_value = data.get("review")
    review: Mapping[str, Any] = review_value if isinstance(review_value, Mapping) else {}
    return {
        "schema": "laclaugpt.ai26.public-record.v1",
        "record_ref": source_reference(data),
        "arenas": list(arena_ids(data)),
        "privacy": {
            "classification": "restricted",
            "identity": "withheld",
            "quotations": "withheld",
            "source_url": "withheld",
            "reason": reason,
        },
        "analysis_status": analysis.get("status", ""),
        "review_status": review.get("status", ""),
    }


def analysis_decision(
    record: Mapping[str, Any] | Any,
    *,
    relevance: str | None,
    relevance_status: str | None = None,
) -> dict[str, Any]:
    """Combine the existing relevance decision with the arena privacy boundary.

    This is a policy adapter, not a replacement for Step 0.  It makes the
    contract's three outcomes explicit:

    * ``excluded`` — the existing gate said ``non_relevant``;
    * ``pending_review`` — the gate failed, abstained or returned an unknown
      label; no substantive analysis is claimed;
    * ``analyse_restricted`` / ``analyse`` — relevant content may proceed, with
      the public view either pseudonymous or attributable.

    The caller still runs the locked steps.  Passing ``relevance='relevant'``
    here is not evidence that the gate actually ran; the durable handoff
    decision remains the source of truth.
    """
    label = str(relevance or "").strip().casefold()
    status = str(relevance_status or "").strip().casefold()
    if status == "failed":
        return {"action": "pending_review", "reason": "relevance_gate_failed"}
    if label == "non_relevant":
        return {"action": "excluded", "reason": "step0_non_relevant"}
    if label != "relevant":
        return {"action": "pending_review", "reason": "relevance_unknown"}
    reason = privacy_reason(record)
    return {
        "action": "analyse_restricted" if reason else "analyse",
        "reason": reason or "evidenced_public_role",
        "public_view": public_projection(record),
    }
