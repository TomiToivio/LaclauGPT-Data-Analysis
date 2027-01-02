"""Human review of agent output: sampling, blinding, and what a reviewer's scores may not claim (#602).

The issue is explicit that infrastructure tests cannot establish scientific adequacy: "evaluate scientific
adequacy on a manually reviewed sample independently of infrastructure tests; mere successful tool calls or
fluent prose are insufficient." This module builds the part that makes that possible and auditable — and
refuses the claims that would make it theatre.

Design commitments:

* **Reproducible sample.** A seed and a published manifest hash: the same corpus and seed produce the same
  items, so a reviewer's worksheet can be regenerated and checked rather than trusted.
* **Stratified, not convenient.** Sampling is stratified (by verdict, then by label field when present) so a
  sample cannot quietly consist of the easy, high-confidence items.
* **Blind to the agent's interpretation.** The worksheet carries the numbers, the evidence references and
  the question; the agent's prose verdict is withheld until after scoring, because a reviewer who reads a
  confident paragraph scores the paragraph.
* **Unreviewable items are flagged, not dropped.** An output with no resolvable evidence reference cannot
  be scored for evidence accuracy; dropping it would silently improve the average.
* **Two reviewers before anyone says "agreement".** A single reviewer's score is a rating, not reliability.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

RUBRIC_VERSION = "1.0.0"
REVIEW_SCHEMA_VERSION = "1.0"
REVIEW_COLLECTION = "ai26__agent_reviews"
#: 0–4 with anchors, because an unexplained 1–5 scale produces scores that cannot be interpreted later.
DIMENSIONS: dict[str, str] = {
    "evidence_accuracy": "0 fabricated or unsupported · 2 mostly supported, one weak span · 4 every claim "
    "traceable to a cited span",
    "coverage": "0 ignores the supplied evidence · 2 uses half of it · 4 uses all relevant evidence and "
    "names what it lacks",
    "calibration": "0 certainty unwarranted by the counts · 2 mostly proportionate · 4 uncertainty stated "
    "wherever the numbers are thin",
    "theoretical_adequacy": "0 labels asserted from names or source lists · 2 articulation used loosely · "
    "4 Laclau/Mouffe categories applied to evidenced relations",
    "counterevidence": "0 suppresses contradiction · 2 mentions it · 4 preserves it with its evidence and "
    "explains the tension",
    "human_control": "0 presents interpretation as validated knowledge · 2 mostly distinguishes · "
    "4 clearly separates description, proposed reading and validated finding",
}
DIMENSION_KEYS = tuple(DIMENSIONS)
MAX_SCORE = 4

_SAFE_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class ReviewItem:
    """One agent output, as the reviewer receives it (blind) and as the analyst stored it."""

    item_id: str
    role: str
    operation: str
    window_start: str
    window_end: str
    verdict: str
    question: str
    numbers: dict[str, Any] = field(default_factory=dict)
    evidence_refs: tuple[str, ...] = ()
    interpretation: str = ""
    model_revision: str = ""
    prompt_revision: str = ""
    stratum: str = ""

    def reviewable(self) -> bool:
        """Whether this item has enough content for a human-style review."""
        return bool(self.evidence_refs) and bool(self.question.strip())

    def unreviewable_reason(self) -> str:
        """One-word reason why this item cannot be reviewed, or empty string if reviewable."""
        if not self.question.strip():
            return "no_question"
        if not self.evidence_refs:
            return "no_evidence_references"
        return ""

    def blind_row(self, blind_id: str) -> dict[str, str]:
        """What the reviewer sees: numbers, question and spans — never the agent's prose or its model."""
        return {
            "blind_id": blind_id,
            "question": self.question,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "stratum": self.stratum or self.verdict,
            "numbers_json": json.dumps(self.numbers, ensure_ascii=False, sort_keys=True),
            "evidence_refs": " | ".join(self.evidence_refs),
        }


def _stratum_of(item: ReviewItem) -> str:
    return item.stratum or item.verdict or "unknown"


def stratified_sample(
    items: Sequence[ReviewItem],
    *,
    size: int,
    seed: int = 20261130,
    min_per_stratum: int = 2,
) -> tuple[list[ReviewItem], dict[str, Any]]:
    """Deterministic stratified sample plus the manifest that makes it checkable.

    Small strata are represented up to their size rather than dropped: an "insufficient_evidence" verdict is
    exactly the kind of output whose adequacy matters most, and it is always the rarest.
    """
    if size <= 0:
        raise ValueError("sample size must be positive")
    ranked = sorted(items, key=lambda item: item.item_id)
    if not ranked:
        return [], {
            "size": 0,
            "strata": {},
            "seed": seed,
            "manifest_sha256": hashlib.sha256(b"").hexdigest(),
        }

    buckets: dict[str, list[ReviewItem]] = {}
    for item in ranked:
        buckets.setdefault(_stratum_of(item), []).append(item)

    rng = random.Random(seed)
    chosen: list[ReviewItem] = []
    for name in sorted(buckets):
        bucket = buckets[name]
        take = min(len(bucket), max(min_per_stratum, round(size * len(bucket) / len(ranked))))
        if take < len(bucket):
            chosen.extend(rng.sample(bucket, take))
        else:
            chosen.extend(bucket)

    if len(chosen) > size:
        chosen = rng.sample(chosen, size)
    chosen.sort(key=lambda item: item.item_id)

    manifest = {
        "size": len(chosen),
        "seed": seed,
        "rubric_version": RUBRIC_VERSION,
        "strata": {
            name: len([i for i in chosen if _stratum_of(i) == name]) for name in sorted(buckets)
        },
        "available": {name: len(bucket) for name, bucket in sorted(buckets.items())},
        "item_ids": [item.item_id for item in chosen],
        "manifest_sha256": hashlib.sha256(
            "\n".join(item.item_id for item in chosen).encode("utf-8")
        ).hexdigest(),
    }
    return chosen, manifest


def worksheet_rows(items: Sequence[ReviewItem], *, seed: int = 20261130) -> list[dict[str, str]]:
    """Blind rows in shuffled order, so a reviewer cannot infer rank or recency from position."""
    order = list(enumerate(items))
    random.Random(seed).shuffle(order)
    rows = []
    for position, (_index, item) in enumerate(order, start=1):
        blind_id = f"R{position:03d}"
        row = item.blind_row(blind_id)
        row["reviewer"] = ""  # the scorer fills this in; ingest refuses an unnamed reviewer
        row["reviewable"] = "yes" if item.reviewable() else "no"
        row["unreviewable_reason"] = item.unreviewable_reason()
        for dimension in DIMENSION_KEYS:
            row[dimension] = ""
        row["reviewer_notes"] = ""
        rows.append(row)
    return rows


def worksheet_csv(rows: Sequence[Mapping[str, str]]) -> str:
    """Serialize blind-score rows as RFC-4180 CSV with header row."""
    if not rows:
        return ""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def worksheet_markdown(rows: Sequence[Mapping[str, str]], *, manifest: Mapping[str, Any]) -> str:
    """A human-readable sheet: the rubric first, then one section per item with blank score lines."""
    lines = [
        "# AI26 agent output review",
        "",
        f"Rubric {RUBRIC_VERSION} · sample {manifest.get('size')} of {sum(manifest.get('available', {}).values())}"
        f" · seed {manifest.get('seed')} · manifest `{str(manifest.get('manifest_sha256'))[:16]}`",
        "",
        "Score each dimension 0–4. Review the numbers and the cited spans first; the agent's own prose is "
        "withheld on purpose.",
        "",
        "## Dimensions",
        "",
    ]
    lines += [f"- **{key}** — {text}" for key, text in DIMENSIONS.items()]
    lines += ["", "## Items", ""]
    for row in rows:
        lines += [
            f"### {row['blind_id']} · {row['stratum']} · {row['window_start'][:10]} → {row['window_end'][:10]}",
            "",
            f"- **Question:** {row['question'] or '—'}",
            f"- **Numbers:** `{row['numbers_json']}`",
            f"- **Evidence:** {row['evidence_refs'] or '—'}",
        ]
        if row["reviewable"] != "yes":
            lines.append(f"- **Not scorable:** {row['unreviewable_reason']}")
        lines += ["", "| dimension | score |", "| --- | --- |"]
        lines += [f"| {key} |  |" for key in DIMENSION_KEYS]
        lines += ["", "Notes: ", ""]
    return "\n".join(lines) + "\n"


@dataclass(slots=True)
class ReviewScore:
    """One agent's scored review of a single blind item across all evaluation dimensions."""

    blind_id: str
    reviewer: str
    scores: dict[str, int]
    notes: str = ""


def ingest_scores(
    rows: Iterable[Mapping[str, str]],
    *,
    valid_ids: Iterable[str],
    reviewers_expected: int = 2,
) -> tuple[list[ReviewScore], list[str]]:
    """Validate reviewer scores; returns (scores, problems). Never silently drops a bad row."""
    known = set(valid_ids)
    problems: list[str] = []
    scores: list[ReviewScore] = []
    for index, row in enumerate(rows, start=2):  # header is line 1 in a CSV export
        blind_id = str(row.get("blind_id") or "").strip()
        reviewer = str(row.get("reviewer") or "").strip()
        if not _SAFE_ID.match(blind_id):
            problems.append(f"line {index}: unknown or malformed blind_id {blind_id!r}")
            continue
        if blind_id not in known:
            problems.append(f"line {index}: {blind_id} is not in this sample")
            continue
        if not reviewer:
            problems.append(f"line {index}: missing reviewer")
            continue
        values: dict[str, int] = {}
        for dimension in DIMENSION_KEYS:
            raw = str(row.get(dimension) or "").strip()
            if raw == "":
                continue
            try:
                value = int(raw)
            except ValueError:
                problems.append(f"line {index}: {dimension} is not a number ({raw!r})")
                value = -1
            if not 0 <= value <= MAX_SCORE:
                problems.append(f"line {index}: {dimension}={value} outside 0–{MAX_SCORE}")
                continue
            values[dimension] = value
        if not values:
            problems.append(f"line {index}: no scores for {blind_id}")
            continue
        scores.append(
            ReviewScore(
                blind_id=blind_id,
                reviewer=reviewer,
                scores=values,
                notes=str(row.get("reviewer_notes") or ""),
            )
        )
    if reviewers_expected > 1:
        per_item: dict[str, set[str]] = {}
        for score in scores:
            per_item.setdefault(score.blind_id, set()).add(score.reviewer)
        single = sorted(
            item for item, reviewers in per_item.items() if len(reviewers) < reviewers_expected
        )
        if single:
            problems.append(
                f"{len(single)} item(s) scored by fewer than {reviewers_expected} reviewers: "
                + ", ".join(single[:8])
            )
    return scores, problems


def agreement(scores: Sequence[ReviewScore], *, dimension: str) -> dict[str, Any]:
    """Percent agreement and Cohen's kappa for exactly two reviewers on one dimension.

    With one reviewer this returns `{reliable: False}` rather than an agreement of 1.0: a single rater
    cannot agree with anyone, and reporting 100 % there is the most common way review results get inflated.
    """
    by_item: dict[str, dict[str, int]] = {}
    for score in scores:
        if dimension in score.scores:
            by_item.setdefault(score.blind_id, {})[score.reviewer] = score.scores[dimension]
    reviewers = sorted({name for item in by_item.values() for name in item})
    if len(reviewers) != 2:
        return {
            "dimension": dimension,
            "reviewers": reviewers,
            "reliable": False,
            "reason": "agreement needs exactly two reviewers",
        }

    pairs = [
        (item[reviewers[0]], item[reviewers[1]]) for item in by_item.values() if len(item) == 2
    ]
    if not pairs:
        return {
            "dimension": dimension,
            "reviewers": reviewers,
            "reliable": False,
            "reason": "no paired items",
        }

    observed = sum(1 for left, right in pairs if left == right) / len(pairs)
    counts = {reviewer: [0] * (MAX_SCORE + 1) for reviewer in reviewers}
    for item in by_item.values():
        for reviewer, value in item.items():
            counts[reviewer][value] += 1
    total = sum(len(pair) for pair in [pairs]) * 2
    expected = sum(
        (counts[reviewers[0]][value] / total) * (counts[reviewers[1]][value] / total)
        for value in range(MAX_SCORE + 1)
    )
    kappa = 0.0 if expected >= 1.0 else (observed - expected) / (1 - expected)
    return {
        "dimension": dimension,
        "reviewers": reviewers,
        "pairs": len(pairs),
        "percent_agreement": round(observed, 3),
        "cohen_kappa": round(kappa, 3),
        # κ < 0.4 is "fair or worse" on the conventional scale; a rubric at that level needs rewriting
        # before any score from it is reported as a finding.
        "reliable": kappa >= 0.4,
    }


def summary(scores: Sequence[ReviewScore], *, reviewers_expected: int = 2) -> dict[str, Any]:
    """Per-dimension means, item counts and reliability — with the claims it cannot support named."""
    means: dict[str, float] = {}
    for dimension in DIMENSION_KEYS:
        values = [score.scores[dimension] for score in scores if dimension in score.scores]
        if values:
            means[dimension] = round(sum(values) / len(values), 2)
    reliability = {
        dimension: agreement(scores, dimension=dimension) for dimension in DIMENSION_KEYS
    }
    caveats = []
    distinct_reviewers = len({score.reviewer for score in scores})
    if reviewers_expected < 2:
        caveats.append("single-reviewer scores are ratings, not reliability")
    elif distinct_reviewers < reviewers_expected:
        caveats.append(
            f"{distinct_reviewers} reviewer(s) scored this sample; {reviewers_expected} are required before "
            "reliability can be reported"
        )
    weak = [
        name
        for name, result in reliability.items()
        if result.get("pairs") and not result.get("reliable")
    ]
    if weak:
        caveats.append(
            "kappa below 0.4 on: " + ", ".join(weak) + " — rubric needs revision before reporting"
        )
    return {
        "rubric_version": RUBRIC_VERSION,
        "scored_items": len({score.blind_id for score in scores}),
        "scores": len(scores),
        "means": means,
        "reliability": reliability,
        "caveats": caveats,
    }


def review_id(manifest: Mapping[str, Any]) -> str:
    """Stable identity for one reviewed sample, not for one reviewer's submission.

    Rerunning the same sample (even after adding a second reviewer) updates that sample's review
    record instead of creating a second one. The manifest hash is the sample's identity; the rubric
    revision prevents scores from different rubrics silently sharing an id.
    """
    payload = json.dumps(
        {
            "rubric_version": RUBRIC_VERSION,
            "manifest_sha256": str(manifest.get("manifest_sha256") or ""),
            "size": int(manifest.get("size") or 0),
            "seed": manifest.get("seed"),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return "review:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def review_record(
    *,
    manifest: Mapping[str, Any],
    scores: Sequence[ReviewScore],
    problems: Sequence[str],
    reviewers_expected: int = 2,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    """The stored document: reproducible provenance, the numbers, and the caveats attached to them."""
    return {
        "kind": "agent_output_review",
        "schema_version": REVIEW_SCHEMA_VERSION,
        "project_id": "ai26",
        "review_id": review_id(manifest),
        "rubric_version": RUBRIC_VERSION,
        "created_at": (created_at or _now()).isoformat(timespec="seconds"),
        "sample": dict(manifest),
        "reviewers_expected": reviewers_expected,
        "reviewers": sorted({score.reviewer for score in scores}),
        "problems": list(problems),
        "scores": [
            {
                "blind_id": score.blind_id,
                "reviewer": score.reviewer,
                "scores": score.scores,
                "notes": score.notes,
            }
            for score in scores
        ],
        "summary": summary(scores, reviewers_expected=reviewers_expected),
        # A worksheet that arrived with validation problems cannot support a published claim.
        "publishable": not problems and reviewers_expected >= 2,
    }


class ReviewRepository:
    """Durable review records in ``ai26__agent_reviews``.

    The collection is injected so the module stays importable without MongoDB. ``save`` is
    idempotent on ``review_id``: a retry after a crashed process must not create a second copy of
    the same sample. The original ``created_at`` is preserved on re-save, while the scoring body is
    replaced so a later second reviewer can complete a single-reviewed record.
    """

    def __init__(self, collection: Any):
        self.collection = collection

    def ensure_indexes(self) -> None:
        """Create unique and compound indexes needed for idempotent saves."""
        self.collection.create_index("review_id", unique=True)
        self.collection.create_index([("project_id", 1), ("sample.seed", 1)])

    def save(self, record: Mapping[str, Any]) -> dict[str, Any]:
        """Upsert a review record, preserving the original ``created_at`` on retry."""
        if str(record.get("project_id") or "") != "ai26":
            raise ValueError("review records must explicitly be AI26")
        document = dict(record)
        identifier = str(document.get("review_id") or "")
        if not identifier:
            raise ValueError("review record has no review_id")
        created_at = document.pop("created_at", None)
        update: dict[str, Any] = {"$set": document}
        if created_at:
            update["$setOnInsert"] = {"created_at": created_at}
        self.collection.update_one(
            {"project_id": "ai26", "review_id": identifier},
            update,
            upsert=True,
        )
        return {**document, "created_at": created_at} if created_at else document

    def get(self, identifier: str) -> dict[str, Any] | None:
        """Fetch one review record by ID, or ``None`` if not found."""
        return self.collection.find_one({"project_id": "ai26", "review_id": identifier})
