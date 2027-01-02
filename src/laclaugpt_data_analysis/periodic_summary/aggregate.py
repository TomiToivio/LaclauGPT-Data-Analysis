"""Deterministic aggregation of canonical records into periodic summaries: windows, scope matching and statistics."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from ..canonical import CanonicalRecord
from ..formation_vocabulary import is_countable_formation
from .models import (
    DEFAULT_INTERVAL,
    REPORT_GENERATOR_VERSION,
    SUMMARY_SCHEMA_VERSION,
    CoverageStatistics,
    PeriodicDiscourseSummary,
    PeriodicSummaryLimits,
    PeriodicSummaryStatistics,
    RelationMetric,
    SummaryScope,
    TrendMetric,
)
from .render import render_markdown


def _ensure_aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def record_timestamp(record: CanonicalRecord) -> datetime | None:
    value = record.source.created_at or record.source.collected_at
    return _ensure_aware(value) if value is not None else None


def floor_window(
    value: datetime, interval: timedelta = DEFAULT_INTERVAL
) -> tuple[datetime, datetime]:
    value = _ensure_aware(value)
    seconds = int(interval.total_seconds())
    if seconds <= 0:
        raise ValueError("interval must be positive")
    epoch = int(value.timestamp())
    start_epoch = epoch - (epoch % seconds)
    start = datetime.fromtimestamp(start_epoch, tz=UTC)
    return start, start + interval


def latest_completed_window(
    now: datetime | None = None,
    interval: timedelta = DEFAULT_INTERVAL,
) -> tuple[datetime, datetime]:
    current_start, _ = floor_window(now or datetime.now(UTC), interval)
    return current_start - interval, current_start


def corpus_windows(
    records: Iterable[CanonicalRecord],
    interval: timedelta = DEFAULT_INTERVAL,
) -> list[tuple[datetime, datetime]]:
    timestamps = sorted(ts for record in records if (ts := record_timestamp(record)) is not None)
    if not timestamps:
        return []
    start, _ = floor_window(timestamps[0], interval)
    _, last_end = floor_window(timestamps[-1], interval)
    windows: list[tuple[datetime, datetime]] = []
    cursor = start
    while cursor < last_end:
        windows.append((cursor, cursor + interval))
        cursor += interval
    return windows


def _labels(record: CanonicalRecord, field: str) -> list[Any]:
    return list(getattr(record.analysis, field, []) or [])


def _topic_items(record: CanonicalRecord) -> list[Any]:
    return list(getattr(record.analysis, "topics", []) or [])


def _item_label(item: Any) -> str:
    return str(getattr(item, "canonical_label", None) or getattr(item, "label", None) or "").strip()


def _topic_labels(record: CanonicalRecord) -> set[str]:
    return {label.casefold() for item in _topic_items(record) if (label := _item_label(item))}


def _metadata_value(record: CanonicalRecord, key: str) -> str:
    raw = record.source.raw_metadata
    mapping = {
        "source": record.source.platform,
        "platform": record.source.platform,
        "author": record.source.author or record.source.author_fullname,
        "actor": record.source.author or record.source.author_fullname,
        "arena": str(raw.get("arena") or ""),
        "language": record.content.language or record.source.language,
        "country": record.source.country,
        "region": str(raw.get("region") or ""),
        "document_type": record.source.source_type,
        "source_type": record.source.source_type,
    }
    return str(mapping.get(key, raw.get(key, "")) or "")


def record_matches_scope(record: CanonicalRecord, scope: SummaryScope) -> bool:
    if scope.dimension == "overall":
        return True
    wanted = scope.value.casefold()
    if scope.dimension == "signifier":
        return wanted in {_item_label(item).casefold() for item in _labels(record, "signifiers")}
    if scope.dimension == "formation":
        return wanted in {
            _item_label(item).casefold()
            for item in _labels(record, "formations")
            if is_countable_formation(item)
        }
    if scope.dimension in {"topic", "theme"}:
        labels = _topic_labels(record) | {
            _item_label(item).casefold() for item in _labels(record, "themes")
        }
        return wanted in labels
    return wanted == _metadata_value(record, scope.dimension).casefold()


def _statistics_field(record_field: str) -> str:
    return "frontiers" if record_field == "frontier" else record_field


def _previous_counts(
    previous: PeriodicDiscourseSummary | None,
    record_field: str,
) -> dict[str, int]:
    if previous is None:
        return {}
    values = getattr(previous.statistics, _statistics_field(record_field), [])
    return {item.label: item.count for item in values}


def _previous_relation_counts(
    previous: PeriodicDiscourseSummary | None,
) -> dict[tuple[str, str, str], int]:
    if previous is None:
        return {}
    return {
        (item.relation_type, item.source, item.target): item.count
        for item in previous.statistics.relations
    }


def _bounded_append(
    mapping: dict[Any, list[str]],
    key: Any,
    values: Iterable[str],
    limit: int,
) -> None:
    bucket = mapping[key]
    if len(bucket) >= limit:
        return
    seen = set(bucket)
    for value in values:
        if len(bucket) >= limit:
            break
        if value and value not in seen:
            bucket.append(value)
            seen.add(value)


@dataclass
class _AggregateCounts:
    """Counters accumulated from one window's records before the summary metrics are built."""

    family_fields: dict[str, str]
    counts: Any
    dfs: Any
    authors: Any
    sources: Any
    formation_dist: Any
    evidence: Any
    role_meta: Any
    topic_counts: Any
    topic_df: Any
    topic_evidence: Any
    relation_counts: Any
    relation_evidence: Any
    degree: Any
    source_distribution: Any
    language_distribution: Any
    all_authors: Any
    failed: Any


def _count_records(
    records: Sequence[CanonicalRecord],
    limits: PeriodicSummaryLimits,
) -> _AggregateCounts:
    """Count labels, evidence, topics and relations across the window's records."""
    family_fields = {
        "signifiers": "signifiers",
        "formations": "formations",
        "us": "us",
        "them": "them",
        "frontiers": "frontier",
        "affects": "affects",
        "themes": "themes",
    }
    counts = {family: Counter() for family in family_fields}
    dfs = {family: Counter() for family in family_fields}
    authors = {family: defaultdict(set) for family in family_fields}
    sources = {family: defaultdict(Counter) for family in family_fields}
    formation_dist = {family: defaultdict(Counter) for family in family_fields}
    evidence = {family: defaultdict(list) for family in family_fields}
    role_meta = {family: defaultdict(set) for family in family_fields}
    topic_counts: Counter[str] = Counter()
    topic_df: Counter[str] = Counter()
    topic_evidence: dict[str, list[str]] = defaultdict(list)
    relation_counts: Counter[tuple[str, str, str]] = Counter()
    relation_evidence: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    degree: Counter[str] = Counter()
    source_distribution: Counter[str] = Counter()
    language_distribution: Counter[str] = Counter()
    all_authors: set[str] = set()
    failed = 0

    for record in records:
        source = record.source.platform or "unknown"
        language = record.content.language or record.source.language or "unknown"
        author = record.source.author or record.source.author_fullname
        source_distribution[source] += 1
        language_distribution[language] += 1
        if author:
            all_authors.add(author)
        if record.analysis.status != "analyzed":
            failed += 1
        record_formations = {
            _item_label(item)
            for item in _labels(record, "formations")
            if _item_label(item) and is_countable_formation(item)
        }

        for family, field in family_fields.items():
            seen_labels: set[str] = set()
            for item in _labels(record, field):
                label = _item_label(item)
                if not label or (family == "formations" and not is_countable_formation(item)):
                    continue
                counts[family][label] += 1
                seen_labels.add(label)
                if author:
                    authors[family][label].add(author)
                sources[family][label][source] += 1
                for formation in record_formations:
                    formation_dist[family][label][formation] += 1
                refs = list(getattr(item, "evidence_ids", []) or []) or [record.source_url]
                _bounded_append(
                    evidence[family],
                    label,
                    refs,
                    limits.max_evidence_refs_per_metric,
                )
                if getattr(item, "kind", None):
                    role_meta[family][label].add(str(item.kind))
            for label in seen_labels:
                dfs[family][label] += 1

        seen_topics: set[str] = set()
        for item in _topic_items(record):
            label = _item_label(item)
            if not label:
                continue
            topic_counts[label] += 1
            seen_topics.add(label)
            _bounded_append(
                topic_evidence,
                label,
                [record.source_url],
                limits.max_evidence_refs_per_metric,
            )
        for label in seen_topics:
            topic_df[label] += 1

        for relation in record.analysis.relations:
            key = (relation.relation_type, relation.source_ref, relation.target_ref)
            relation_counts[key] += 1
            _bounded_append(
                relation_evidence,
                key,
                relation.evidence_ids or [record.source_url],
                limits.max_evidence_refs_per_metric,
            )
            degree[relation.source_ref] += 1
            degree[relation.target_ref] += 1

    return _AggregateCounts(
        family_fields=family_fields,
        counts=counts,
        dfs=dfs,
        authors=authors,
        sources=sources,
        formation_dist=formation_dist,
        evidence=evidence,
        role_meta=role_meta,
        topic_counts=topic_counts,
        topic_df=topic_df,
        topic_evidence=topic_evidence,
        relation_counts=relation_counts,
        relation_evidence=relation_evidence,
        degree=degree,
        source_distribution=source_distribution,
        language_distribution=language_distribution,
        all_authors=all_authors,
        failed=failed,
    )


def _aggregate_records(
    records: Sequence[CanonicalRecord],
    previous: PeriodicDiscourseSummary | None,
    limits: PeriodicSummaryLimits,
) -> PeriodicSummaryStatistics:
    agg = _count_records(records, limits)
    total = max(1, len(records))
    stats = PeriodicSummaryStatistics(
        coverage=CoverageStatistics(
            record_count=len(records),
            distinct_authors=len(agg.all_authors),
            source_distribution=dict(agg.source_distribution),
            language_distribution=dict(agg.language_distribution),
            failed_or_incomplete=agg.failed,
        )
    )

    for family, field in agg.family_fields.items():
        old = _previous_counts(previous, field)
        metrics: list[TrendMetric] = []
        for label, count in agg.counts[family].most_common(limits.max_labels_per_family):
            metrics.append(
                TrendMetric(
                    label=label,
                    count=count,
                    document_frequency=agg.dfs[family][label],
                    normalized_frequency=agg.dfs[family][label] / total,
                    delta=count - old.get(label, 0) if previous is not None else None,
                    distinct_authors=len(agg.authors[family][label]),
                    source_distribution=dict(agg.sources[family][label]),
                    formation_distribution=dict(agg.formation_dist[family][label]),
                    evidence_refs=agg.evidence[family][label],
                    metadata={"candidate_roles": sorted(agg.role_meta[family][label])},
                )
            )
        if previous is not None:
            present = agg.counts[family]
            for label, old_count in old.items():
                if label not in present and len(metrics) < limits.max_labels_per_family:
                    metrics.append(TrendMetric(label=label, delta=-old_count))
        setattr(stats, family, metrics)

    old_topics = {
        item.label: item.count for item in (previous.statistics.topics if previous else [])
    }
    stats.topics = [
        TrendMetric(
            label=label,
            count=count,
            document_frequency=agg.topic_df[label],
            normalized_frequency=agg.topic_df[label] / total,
            delta=count - old_topics.get(label, 0) if previous else None,
            evidence_refs=agg.topic_evidence[label],
        )
        for label, count in agg.topic_counts.most_common(limits.max_labels_per_family)
    ]
    if previous:
        for label, old_count in old_topics.items():
            if label not in agg.topic_counts and len(stats.topics) < limits.max_labels_per_family:
                stats.topics.append(TrendMetric(label=label, delta=-old_count))

    old_rel = _previous_relation_counts(previous)
    stats.relations = [
        RelationMetric(
            relation_type=key[0],
            source=key[1],
            target=key[2],
            count=count,
            delta=count - old_rel.get(key, 0) if previous else None,
            evidence_refs=agg.relation_evidence[key],
        )
        for key, count in agg.relation_counts.most_common(limits.max_relations)
    ]
    if previous:
        present = agg.relation_counts
        for key, old_count in old_rel.items():
            if key not in present and len(stats.relations) < limits.max_relations:
                stats.relations.append(
                    RelationMetric(
                        relation_type=key[0],
                        source=key[1],
                        target=key[2],
                        delta=-old_count,
                    )
                )

    old_degree = previous.statistics.graph_degree if previous else {}
    stats.graph_degree = dict(agg.degree)
    stats.graph_degree_delta = {
        node: value - old_degree.get(node, 0)
        for node, value in agg.degree.items()
        if value - old_degree.get(node, 0)
    }
    if previous:
        for node, value in old_degree.items():
            if node not in agg.degree and value:
                stats.graph_degree_delta[node] = -value
    stats.change_categories = _changes(stats)
    return stats


def _changes(statistics: PeriodicSummaryStatistics) -> dict[str, list[str]]:
    result: dict[str, list[str]] = defaultdict(list)
    for family in (
        "signifiers",
        "formations",
        "us",
        "them",
        "frontiers",
        "affects",
        "topics",
        "themes",
    ):
        for item in getattr(statistics, family):
            if item.delta is None:
                continue
            if item.count == 0 and item.delta < 0:
                result["disappearing"].append(f"{family}:{item.label}")
            elif item.delta > 0 and item.count == item.delta:
                result["new"].append(f"{family}:{item.label}")
            elif item.delta > 0:
                result["increasing"].append(f"{family}:{item.label}")
            elif item.delta < 0:
                result["decreasing"].append(f"{family}:{item.label}")
            else:
                result["stable"].append(f"{family}:{item.label}")
    if any(item.delta for item in statistics.frontiers):
        result["frontier_shift"].append("frontier composition changed")
    return dict(result)


def _summary_id(
    project_id: str,
    scope: SummaryScope,
    start: datetime,
    end: datetime,
) -> str:
    payload = json.dumps(
        {
            "project": project_id,
            "scope": scope.key,
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
        sort_keys=True,
    )
    return "periodic:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def build_periodic_summary(
    records: Iterable[CanonicalRecord],
    *,
    project_id: str,
    window_start: datetime,
    window_end: datetime,
    scope: SummaryScope | None = None,
    previous: PeriodicDiscourseSummary | None = None,
    history: Sequence[PeriodicDiscourseSummary] = (),
    revisions: dict[str, Any] | None = None,
    limits: PeriodicSummaryLimits | None = None,
) -> PeriodicDiscourseSummary:
    scope = scope or SummaryScope()
    limits = limits or PeriodicSummaryLimits()
    start, end = _ensure_aware(window_start), _ensure_aware(window_end)
    if end <= start:
        raise ValueError("window_end must be after window_start")
    considered = 0
    missing_timestamp = 0
    selected: list[CanonicalRecord] = []
    for record in records:
        considered += 1
        timestamp = record_timestamp(record)
        if timestamp is None:
            missing_timestamp += 1
            continue
        if start <= timestamp < end and record_matches_scope(record, scope):
            selected.append(record)
    statistics = _aggregate_records(selected, previous, limits)
    statistics.coverage.records_considered = considered
    statistics.coverage.missing_timestamp = missing_timestamp
    cutoff = max((record_timestamp(record) for record in selected), default=None)
    previous_ids: list[str] = []
    prior_items = ([previous] if previous else []) + list(history)
    for item in prior_items:
        if item and item.scope.key == scope.key and item.id not in previous_ids:
            previous_ids.append(item.id)
    previous_ids = previous_ids[: limits.history_depth]
    revision_payload = dict(revisions or {})
    generated_at = datetime.now(UTC)
    summary = PeriodicDiscourseSummary(
        id=_summary_id(project_id, scope, start, end),
        project_id=project_id,
        scope=scope,
        window_start=start,
        window_end=end,
        interval_seconds=int((end - start).total_seconds()),
        source_data_cutoff=cutoff,
        previous_summary_ids=previous_ids,
        statistics=statistics,
        evidence_refs=sorted({record.source_url for record in selected})[
            : limits.max_evidence_refs_per_metric * 10
        ],
        generated_at=generated_at,
        provenance={
            "schema_version": SUMMARY_SCHEMA_VERSION,
            "report_generator_version": REPORT_GENERATOR_VERSION,
            "project": project_id,
            "scope": scope.key,
            "window_start": start.isoformat(),
            "window_end": end.isoformat(),
            "source_data_cutoff": cutoff.isoformat() if cutoff else None,
            "records_considered": considered,
            "records_selected": len(selected),
            "previous_summary_ids": previous_ids,
            "revisions": revision_payload,
            "configuration_revision": revision_payload.get("configuration_revision")
            or revision_payload.get("config_revision"),
            "codebook_revision": revision_payload.get("codebook_revision"),
            "generated_at": generated_at.isoformat(),
            "limits": limits.model_dump(mode="json"),
            "previous_summary_context_only": bool(previous_ids),
        },
    )
    summary.narrative = render_markdown(summary)[: limits.max_narrative_chars]
    return summary


def grouped_summaries(
    records: Iterable[CanonicalRecord],
    *,
    project_id: str,
    window_start: datetime,
    window_end: datetime,
    group_by: Sequence[str] = (),
    previous: dict[str, PeriodicDiscourseSummary] | None = None,
    revisions: dict[str, Any] | None = None,
    limits: PeriodicSummaryLimits | None = None,
) -> list[PeriodicDiscourseSummary]:
    values = list(records)
    scopes = [SummaryScope()]
    for dimension in group_by:
        discovered: set[str] = set()
        for record in values:
            if dimension == "signifier":
                discovered.update(
                    _item_label(item) for item in record.analysis.signifiers if _item_label(item)
                )
            elif dimension == "formation":
                discovered.update(
                    _item_label(item) for item in record.analysis.formations if _item_label(item)
                )
            elif dimension in {"topic", "theme"}:
                discovered.update(
                    _item_label(item) for item in _topic_items(record) if _item_label(item)
                )
                discovered.update(
                    _item_label(item) for item in record.analysis.themes if _item_label(item)
                )
            else:
                value = _metadata_value(record, dimension)
                if value:
                    discovered.add(value)
        scopes.extend(
            SummaryScope(dimension=dimension, value=value) for value in sorted(discovered)
        )
    previous = previous or {}
    return [
        build_periodic_summary(
            values,
            project_id=project_id,
            window_start=window_start,
            window_end=window_end,
            scope=scope,
            previous=previous.get(scope.key),
            revisions=revisions,
            limits=limits,
        )
        for scope in scopes
    ]
