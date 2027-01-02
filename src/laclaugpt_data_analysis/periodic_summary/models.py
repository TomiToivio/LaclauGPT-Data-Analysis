"""Summary schemas and limits for periodic discourse summaries."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

SUMMARY_SCHEMA_VERSION = "periodic-summary-v2"
DEFAULT_INTERVAL = timedelta(hours=24)
REPORT_GENERATOR_VERSION = "2"


class SummaryScope(BaseModel):
    dimension: str = "overall"
    value: str = "all"

    @property
    def key(self) -> str:
        return "overall" if self.dimension == "overall" else f"{self.dimension}={self.value}"

    @classmethod
    def parse(cls, value: str | None) -> "SummaryScope":
        if not value or value.casefold() == "overall":
            return cls()
        if "=" not in value:
            raise ValueError("scope must be 'overall' or DIMENSION=VALUE")
        dimension, selected = value.split("=", 1)
        if not dimension.strip() or not selected.strip():
            raise ValueError("scope must include both dimension and value")
        return cls(dimension=dimension.strip(), value=selected.strip())


class PeriodicSummaryLimits(BaseModel):
    max_evidence_refs_per_metric: int = Field(default=50, ge=1, le=10_000)
    max_labels_per_family: int = Field(default=100, ge=1, le=100_000)
    max_relations: int = Field(default=250, ge=1, le=100_000)
    max_context_chars: int = Field(default=12_000, ge=500, le=100_000)
    max_narrative_chars: int = Field(default=20_000, ge=500, le=200_000)
    history_depth: int = Field(default=7, ge=1, le=30)
    minimum_prominence_count: int = Field(default=1, ge=1)
    minimum_prominence_document_frequency: int = Field(default=1, ge=1)


class TrendMetric(BaseModel):
    label: str
    count: int = 0
    document_frequency: int = 0
    normalized_frequency: float = 0.0
    delta: int | None = None
    distinct_authors: int = 0
    source_distribution: dict[str, int] = Field(default_factory=dict)
    formation_distribution: dict[str, int] = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RelationMetric(BaseModel):
    relation_type: str
    source: str
    target: str
    count: int = 0
    delta: int | None = None
    evidence_refs: list[str] = Field(default_factory=list)


class CoverageStatistics(BaseModel):
    record_count: int = 0
    records_considered: int = 0
    missing_timestamp: int = 0
    distinct_authors: int = 0
    source_distribution: dict[str, int] = Field(default_factory=dict)
    language_distribution: dict[str, int] = Field(default_factory=dict)
    failed_or_incomplete: int = 0


class PeriodicSummaryStatistics(BaseModel):
    coverage: CoverageStatistics = Field(default_factory=CoverageStatistics)
    signifiers: list[TrendMetric] = Field(default_factory=list)
    formations: list[TrendMetric] = Field(default_factory=list)
    us: list[TrendMetric] = Field(default_factory=list)
    them: list[TrendMetric] = Field(default_factory=list)
    frontiers: list[TrendMetric] = Field(default_factory=list)
    affects: list[TrendMetric] = Field(default_factory=list)
    topics: list[TrendMetric] = Field(default_factory=list)
    themes: list[TrendMetric] = Field(default_factory=list)
    relations: list[RelationMetric] = Field(default_factory=list)
    graph_degree: dict[str, int] = Field(default_factory=dict)
    graph_degree_delta: dict[str, int] = Field(default_factory=dict)
    change_categories: dict[str, list[str]] = Field(default_factory=dict)


class PeriodicDiscourseSummary(BaseModel):
    id: str
    schema_version: str = SUMMARY_SCHEMA_VERSION
    project_id: str
    scope: SummaryScope = Field(default_factory=SummaryScope)
    window_start: datetime
    window_end: datetime
    interval_seconds: int = 86_400
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    source_data_cutoff: datetime | None = None
    previous_summary_ids: list[str] = Field(default_factory=list)
    statistics: PeriodicSummaryStatistics = Field(default_factory=PeriodicSummaryStatistics)
    narrative: str = ""
    evidence_refs: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)

    @property
    def sha256(self) -> str:
        payload = self.model_dump(mode="json", exclude={"generated_at"})
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def context_payload(self, *, max_items: int = 10) -> dict[str, Any]:
        stats = self.statistics

        def top(items: list[TrendMetric]) -> list[dict[str, Any]]:
            return [
                {
                    "label": item.label,
                    "count": item.count,
                    "df": item.document_frequency,
                    "delta": item.delta,
                }
                for item in items[:max_items]
            ]

        relation_changes = [
            {
                "type": item.relation_type,
                "source": item.source,
                "target": item.target,
                "delta": item.delta,
            }
            for item in stats.relations
            if item.delta
        ][:max_items]
        return {
            "label": "historical situational context; not current-source evidence",
            "report_id": self.id,
            "window_start": self.window_start.isoformat(),
            "window_end": self.window_end.isoformat(),
            "scope": self.scope.key,
            "top_signifiers": top(stats.signifiers),
            "top_formations": top(stats.formations),
            "top_frontiers": top(stats.frontiers),
            "top_topics": top(stats.topics),
            "major_changes": stats.change_categories,
            "relation_changes": relation_changes,
            "coverage": stats.coverage.model_dump(mode="json"),
            "narrative_excerpt": self.narrative[:2500],
        }

    def context_text(self, *, max_chars: int = 12_000) -> str:
        header = "HISTORICAL SUMMARY CONTEXT - NOT CURRENT-SOURCE EVIDENCE\n"
        payload = json.dumps(
            self.context_payload(),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return (header + payload)[:max_chars]


class NarrativeProposal(BaseModel):
    markdown: str
