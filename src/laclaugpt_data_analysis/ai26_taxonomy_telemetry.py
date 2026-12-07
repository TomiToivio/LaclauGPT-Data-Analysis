"""Per-run accounting for taxonomy catch-all coercion (issue #763).

The catch-all exists on purpose: `social_semiotic._record_taxonomy_substitution` rewrites a value the
vocabulary does not have into `other` instead of failing the row, and keeps the original string in a
bounded in-memory ledger that nothing drained. The ledger was drained only by tests, so the coercion was
auditable in a log line and nowhere else — which means a distribution over `types` or over composition
`features` was silently a mixture of genuine `other` and coerced near-misses, with no way to say how much.

This module turns the ledger into a measurement:

* `summarise_substitutions` aggregates it into a bounded document (stage, field, coerced value, count,
  codebook revision) that a paper can report a contamination rate from.
* `write_cycle_summary` writes that document once per cycle, idempotently, beside the analysis collections.

It never changes what the pipeline decides. It only records what the pipeline already did.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

#: A run with heavy drift should not be able to grow an unbounded document. Groups beyond this are
#: counted in `groups_truncated` so the total stays exact even when the breakdown does not.
MAX_GROUPS = 200

#: Collection suffix, resolved from the failures collection's own name so the namespace convention
#: (`ai26__…`, `fi27__…`) is inherited rather than hard-coded.
_FAILURES_SUFFIX = "analysis_failures"
_DRIFT_SUFFIX = "analysis_taxonomy_drift"


def drift_collection_name(failures_collection_name: str) -> str:
    """`ai26__analysis_failures` -> `ai26__analysis_taxonomy_drift`.

    Raises rather than inventing a name, because a drift collection written under a guess would be
    invisible to whoever looks for it later.
    """
    if failures_collection_name.endswith(_FAILURES_SUFFIX):
        prefix = failures_collection_name[: -len(_FAILURES_SUFFIX)]
        return f"{prefix}{_DRIFT_SUFFIX}"
    return f"{failures_collection_name}_{_DRIFT_SUFFIX}"


def summarise_substitutions(
    substitutions: Iterable[Mapping[str, Any]],
    *,
    project_id: str,
    run_id: str,
    codebook_revision: str,
    stage: str = "stage_1",
    cycle_id: str,
    max_groups: int = MAX_GROUPS,
) -> dict[str, Any] | None:
    """Aggregate drained substitutions into a bounded, reportable document.

    Returns ``None`` when nothing was coerced, so a clean cycle writes no document at all rather than a
    row of zeroes that someone later mistakes for evidence of a problem.
    """
    counter: Counter[tuple[str, str, str]] = Counter()
    for item in substitutions:
        model = str(item.get("model") or "")
        field = str(item.get("field") or "")
        value = str(item.get("value") or "")
        if not field:
            continue
        counter[(model, field, value)] += 1

    total = sum(counter.values())
    if total == 0:
        return None

    ordered = counter.most_common(max_groups)
    groups = [
        {"model": model, "field": field, "value": value, "count": count}
        for (model, field, value), count in ordered
    ]
    return {
        "project_id": project_id,
        "run_id": run_id,
        "cycle_id": cycle_id,
        "stage": stage,
        "codebook_revision": codebook_revision,
        "total_coerced": total,
        "distinct_values": len(counter),
        "groups": groups,
        "groups_truncated": len(counter) > len(groups),
        "recorded_at": datetime.now(timezone.utc),
    }


def write_cycle_summary(collection: Any, summary: Mapping[str, Any]) -> str:
    """Upsert one cycle summary. Returns ``inserted`` or ``updated``.

    Keyed on (project, run, cycle) so a retried cycle updates its own row instead of double-counting the
    same coercion twice — the same idempotency the rest of the durable store uses.
    """
    key = {
        "project_id": summary["project_id"],
        "run_id": summary["run_id"],
        "cycle_id": summary["cycle_id"],
    }
    existing = collection.find_one(key, {"_id": 1})
    collection.update_one(key, {"$set": dict(summary)}, upsert=True)
    return "updated" if existing else "inserted"


def summarise_and_write(
    failures_collection: Any,
    substitutions: Iterable[Mapping[str, Any]],
    *,
    project_id: str,
    run_id: str,
    codebook_revision: str,
    cycle_id: str,
    stage: str = "stage_1",
) -> dict[str, Any] | None:
    """Convenience wrapper: derive the drift collection from the failures collection and write.

    ``failures_collection`` is the pymongo collection the worker already holds, so callers do not need
    the database handle or the namespace.
    """
    summary = summarise_substitutions(
        substitutions,
        project_id=project_id,
        run_id=run_id,
        codebook_revision=codebook_revision,
        stage=stage,
        cycle_id=cycle_id,
    )
    if summary is None:
        return None
    target = failures_collection.database[drift_collection_name(failures_collection.name)]
    write_cycle_summary(target, summary)
    return summary
