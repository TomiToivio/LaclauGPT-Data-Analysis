"""Separate a change in discourse from a change in what was collected (#602).

A daily report that says "the share of X rose 4 points" is ambiguous in a way that matters: the rise can come
from what the collected sources said, or from the mix of sources that happened to be collected that day. The
second is a property of the collection pipeline, not of the political field, and a report that conflates them
will eventually describe the scraper's schedule as an ideological shift.

So the shift is decomposed, per stratum (platform by default), into three additive parts:

* **composition** — the stratum weights changed, holding each stratum's own rate at its baseline value;
* **behaviour** — the strata kept their weights and changed their own rates;
* **interaction** — both moved, and the product of the two changes is neither of the above.

The three sum exactly to the observed difference in shares, which is the property the tests pin: a
decomposition that does not add up is a rhetorical device, not a measurement.

Two further facts are reported rather than assumed: **sparse cells** (a stratum too small to carry a share
without a warning) and **late arrivals** — records that fall inside a window by source time but were inserted
after it closed, which is what makes a past report's numbers move when it is regenerated.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Iterable, Mapping

from .periodic_summary import _ensure_aware, _item_label

__all__ = [
    "CoverageDecomposition",
    "decompose_share",
    "late_arrivals",
    "stratum_table",
]

#: A cell smaller than this is reported as sparse rather than allowed to carry a percentage silently.
DEFAULT_MIN_CELL = 5


@dataclass
class CoverageDecomposition:
    """One label's share change, split into what was collected and what was said."""

    label: str
    group_key: str
    current_share: float | None
    baseline_share: float | None
    delta_percentage_points: float | None
    composition_percentage_points: float | None
    behaviour_percentage_points: float | None
    interaction_percentage_points: float | None
    attributed_to_coverage: bool | None
    current_documents: int
    baseline_documents: int
    strata: list[dict[str, Any]] = field(default_factory=list)
    sparse_cells: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "group_key": self.group_key,
            "current_share": self.current_share,
            "baseline_share": self.baseline_share,
            "delta_percentage_points": self.delta_percentage_points,
            "composition_percentage_points": self.composition_percentage_points,
            "behaviour_percentage_points": self.behaviour_percentage_points,
            "interaction_percentage_points": self.interaction_percentage_points,
            "attributed_to_coverage": self.attributed_to_coverage,
            "current_documents": self.current_documents,
            "baseline_documents": self.baseline_documents,
            "strata": self.strata,
            "sparse_cells": self.sparse_cells,
            "notes": self.notes,
        }


def _group(record: Any, group_key: str) -> str:
    """The stratum a record belongs to, named rather than inferred from its source list."""
    mapping = _as_mapping(record)
    source = mapping.get("source") or {}
    value = source.get(group_key) if isinstance(source, Mapping) else None
    if value in (None, ""):
        value = mapping.get(group_key)
    return str(value or "unknown").strip() or "unknown"


def _as_mapping(record: Any) -> Mapping[str, Any]:
    """Accept a stored mapping or a ``CanonicalRecord``; both describe the same record."""
    if isinstance(record, Mapping):
        return record
    dump = getattr(record, "model_dump", None)
    return dump(mode="python") if callable(dump) else {}


def _analysis_rows(record: Any, field: str) -> list[Any]:
    analysis = _as_mapping(record).get("analysis")
    if not isinstance(analysis, Mapping):
        return []
    rows = analysis.get(field)
    return list(rows) if isinstance(rows, list | tuple) else []


def _label_of(item: Any) -> str:
    """The label of an analysis item, whether it arrived as a model or as a stored mapping."""
    if isinstance(item, Mapping):
        return str(item.get("canonical_label") or item.get("label") or "").strip()
    return _item_label(item)


def _has_label(record: Any, field: str, label: str) -> bool:
    wanted = label.casefold()
    return any(_label_of(item).casefold() == wanted for item in _analysis_rows(record, field))


def stratum_table(
    records: Iterable[Any],
    *,
    label: str,
    field: str = "signifiers",
    group_key: str = "platform",
) -> dict[str, dict[str, Any]]:
    """Documents and label hits per stratum; the denominator is never inferred from the numerator."""
    table: dict[str, dict[str, Any]] = {}
    for record in records:
        stratum = _group(record, group_key)
        row = table.setdefault(stratum, {"documents": 0, "hits": 0})
        row["documents"] += 1
        if _has_label(record, field, label):
            row["hits"] += 1
    return table


def decompose_share(
    current: Iterable[Any],
    baseline: Iterable[Any],
    *,
    label: str,
    field: str = "signifiers",
    group_key: str = "platform",
    min_cell: int = DEFAULT_MIN_CELL,
) -> CoverageDecomposition:
    """Split the change in a label's document share into composition, behaviour and interaction.

    Both inputs must already be windowed by the caller: this function does not decide what "today" is, and it
    never compares a partial day with a whole one.
    """
    if min_cell < 1:
        raise ValueError("min_cell must be at least 1")
    now_rows = list(current)
    before_rows = list(baseline)
    now = stratum_table(now_rows, label=label, field=field, group_key=group_key)
    before = stratum_table(before_rows, label=label, field=field, group_key=group_key)

    now_total = sum(row["documents"] for row in now.values())
    before_total = sum(row["documents"] for row in before.values())

    result = CoverageDecomposition(
        label=label,
        group_key=group_key,
        current_share=None,
        baseline_share=None,
        delta_percentage_points=None,
        composition_percentage_points=None,
        behaviour_percentage_points=None,
        interaction_percentage_points=None,
        attributed_to_coverage=None,
        current_documents=now_total,
        baseline_documents=before_total,
    )
    if not now_total or not before_total:
        result.notes.append(
            "one of the windows has no documents; a share is not computed and no trend is claimed"
        )
        return result

    composition = behaviour = interaction = 0.0
    for stratum in sorted(now.keys() | before.keys()):
        now_row = now.get(stratum, {"documents": 0, "hits": 0})
        before_row = before.get(stratum, {"documents": 0, "hits": 0})
        weight_now = now_row["documents"] / now_total
        weight_before = before_row["documents"] / before_total
        rate_now = now_row["hits"] / now_row["documents"] if now_row["documents"] else None
        rate_before = (
            before_row["hits"] / before_row["documents"] if before_row["documents"] else None
        )

        # A stratum absent from one side has no rate there: use the other side's rate for the composition term
        # and count the whole weight change as composition, rather than pretending the rate went to zero.
        rate_now_used = rate_now if rate_now is not None else rate_before
        rate_before_used = rate_before if rate_before is not None else rate_now
        if rate_now_used is None or rate_before_used is None:  # pragma: no cover - both sides empty
            continue

        composition += (weight_now - weight_before) * rate_before_used
        behaviour += weight_before * (rate_now_used - rate_before_used)
        interaction += (weight_now - weight_before) * (rate_now_used - rate_before_used)

        result.strata.append(
            {
                "stratum": stratum,
                "current_documents": now_row["documents"],
                "baseline_documents": before_row["documents"],
                "current_rate": rate_now,
                "baseline_rate": rate_before,
                "weight_current": weight_now,
                "weight_baseline": weight_before,
            }
        )
        if min(now_row["documents"], before_row["documents"]) < min_cell:
            result.sparse_cells.append(stratum)

    current_share = sum(row["hits"] for row in now.values()) / now_total
    baseline_share = sum(row["hits"] for row in before.values()) / before_total
    delta = current_share - baseline_share

    result.current_share = round(current_share, 6)
    result.baseline_share = round(baseline_share, 6)
    result.delta_percentage_points = round(100 * delta, 6)
    result.composition_percentage_points = round(100 * composition, 6)
    result.behaviour_percentage_points = round(100 * behaviour, 6)
    result.interaction_percentage_points = round(100 * interaction, 6)

    # "Coverage explains the change" is a claim about magnitude, so it is only made when composition accounts
    # for substantially more of the movement than behaviour does.
    if abs(composition) > abs(behaviour) and abs(composition) >= 0.5 * abs(delta) and delta:
        result.attributed_to_coverage = True
    elif abs(behaviour) >= abs(composition) and delta:
        result.attributed_to_coverage = False
    else:
        result.attributed_to_coverage = None

    if result.sparse_cells:
        result.notes.append(
            "sparse cells (fewer than "
            f"{min_cell} documents on one side): {', '.join(result.sparse_cells)}; their rates are reported, "
            "not treated as evidence"
        )
    result.notes.append(
        "composition, behaviour and interaction sum to the observed change; a decomposition that did not add up "
        "would be an argument, not a measurement"
    )
    return result


def _as_moment(value: Any) -> datetime | None:
    """A timestamp from a stored ISO string or a datetime, or ``None`` when it is neither."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


def late_arrivals(
    records: Iterable[Any],
    *,
    window_start: datetime,
    window_end: datetime,
    inserted_key: str = "inserted_at",
    collected_key: str = "collected_at",
) -> dict[str, Any]:
    """Records that belong to a closed window by source time but were stored after it closed.

    A past report that is regenerated later will count these, which is exactly how a historical figure moves
    without any data being corrected. Reporting the count and the worst lag makes the revision visible instead
    of surprising.
    """
    start = _ensure_aware(window_start)
    end = _ensure_aware(window_end)
    if end <= start:
        raise ValueError("window_end must be after window_start")
    count = 0
    worst_lag: float | None = None
    for record in records:
        mapping = _as_mapping(record)
        source = mapping.get("source") or {}
        source = source if isinstance(source, Mapping) else {}
        inserted = mapping.get(inserted_key) or source.get(inserted_key)
        collected = source.get(collected_key) or mapping.get(collected_key)
        if inserted is None or collected is None:
            continue
        inserted_at = _as_moment(inserted)
        collected_at = _as_moment(collected)
        if inserted_at is None or collected_at is None:
            continue
        if not (start <= collected_at < end):
            continue  # belongs to another window; not this window's late arrival
        if inserted_at <= end:
            continue
        count += 1
        lag_seconds = (inserted_at - end).total_seconds()
        worst_lag = lag_seconds if worst_lag is None else max(worst_lag, lag_seconds)
    return {
        "late_arrivals": count,
        "worst_lag_seconds": worst_lag,
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "note": (
            "late arrivals are inside the window by source time and were stored after it closed; regenerating a "
            "past report counts them, so the report's numbers can rise without any record being corrected"
        ),
    }
