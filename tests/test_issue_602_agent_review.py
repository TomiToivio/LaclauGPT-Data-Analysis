"""A review sample must be reproducible and its scores must not be over-claimed (#602).

The acceptance criterion is scientific adequacy on a manually reviewed sample, "independently of
infrastructure tests". These tests pin the parts that make the difference between a review and a ritual:
determinism, stratification, blindness, honest treatment of unscorable items, and refusing to report
agreement from one reviewer.
"""

from __future__ import annotations

import json

from laclaugpt_data_analysis.agent_review import (
    DIMENSION_KEYS,
    RUBRIC_VERSION,
    ReviewItem,
    ReviewRepository,
    ReviewScore,
    agreement,
    ingest_scores,
    review_id,
    review_record,
    stratified_sample,
    summary,
    worksheet_csv,
    worksheet_markdown,
    worksheet_rows,
)


def item(
    idx: int, *, verdict: str = "comparable", refs: tuple[str, ...] = ("record:1",)
) -> ReviewItem:
    return ReviewItem(
        item_id=f"item-{idx:03d}",
        role="discourse-cartographer",
        operation="analysis.trends",
        window_start="2026-11-24T00:00:00+00:00",
        window_end="2026-11-30T00:00:00+00:00",
        verdict=verdict,
        question=f"Did formation {idx} grow?",
        numbers={"current": idx, "baseline": 10, "change_pct": round(idx / 10, 3)},
        evidence_refs=refs,
        interpretation=f"Formation {idx} appears to be rising.",
        model_revision="d3:4b",
        prompt_revision="prompts/ai26/trends_v1.md",
    )


def corpus() -> list[ReviewItem]:
    items = [item(i) for i in range(20)]
    items += [item(100 + i, verdict="coverage_confounded") for i in range(4)]
    items += [item(200 + i, verdict="insufficient_history") for i in range(2)]
    return items


# -- sampling ---------------------------------------------------------------
def test_the_same_seed_produces_the_same_sample() -> None:
    first, manifest_a = stratified_sample(corpus(), size=8, seed=7)
    second, manifest_b = stratified_sample(list(reversed(corpus())), size=8, seed=7)

    assert [i.item_id for i in first] == [i.item_id for i in second]
    assert manifest_a["manifest_sha256"] == manifest_b["manifest_sha256"]


def test_a_different_seed_produces_a_different_sample() -> None:
    first, _ = stratified_sample(corpus(), size=8, seed=1)
    second, _ = stratified_sample(corpus(), size=8, seed=2)

    assert [i.item_id for i in first] != [i.item_id for i in second]


def test_rare_strata_are_represented_not_dropped() -> None:
    sample, manifest = stratified_sample(corpus(), size=6, seed=3)
    verdicts = {i.verdict for i in sample}

    assert "insufficient_history" in verdicts
    assert "coverage_confounded" in verdicts
    assert manifest["strata"]["insufficient_history"] >= 1


def test_the_manifest_can_be_checked_against_the_sample() -> None:
    sample, manifest = stratified_sample(corpus(), size=5, seed=11)

    assert manifest["item_ids"] == [i.item_id for i in sample]
    assert manifest["size"] == len(sample)
    assert sum(manifest["strata"].values()) == len(sample)


def test_an_empty_corpus_is_an_empty_sample_not_a_crash() -> None:
    sample, manifest = stratified_sample([], size=5)

    assert sample == [] and manifest["size"] == 0


# -- worksheet --------------------------------------------------------------
def test_the_worksheet_is_blind_to_the_agents_prose_and_model() -> None:
    sample, manifest = stratified_sample(corpus(), size=6, seed=5)
    rows = worksheet_rows(sample)
    csv_text = worksheet_csv(rows)
    markdown = worksheet_markdown(rows, manifest=manifest)

    assert "appears to be rising" not in csv_text
    assert "d3:4b" not in csv_text
    assert "appears to be rising" not in markdown
    assert "trends_v1" not in markdown


def test_the_worksheet_still_carries_the_numbers_and_the_spans() -> None:
    rows = worksheet_rows([item(3)])

    assert json.loads(rows[0]["numbers_json"])["current"] == 3
    assert rows[0]["evidence_refs"] == "record:1"
    assert rows[0]["question"] == "Did formation 3 grow?"


def test_the_worksheet_order_is_shuffled_but_reproducible() -> None:
    sample, _ = stratified_sample(corpus(), size=10, seed=9)
    first = [row["blind_id"] for row in worksheet_rows(sample, seed=9)]
    second = [row["blind_id"] for row in worksheet_rows(sample, seed=9)]

    assert first == second
    assert len(set(first)) == len(first)


def test_an_output_without_evidence_is_flagged_not_hidden() -> None:
    rows = worksheet_rows([item(1, refs=())])

    assert rows[0]["reviewable"] == "no"
    assert rows[0]["unreviewable_reason"] == "no_evidence_references"


def test_every_rubric_dimension_has_a_blank_score_cell() -> None:
    rows = worksheet_rows([item(1)])

    assert all(row[key] == "" for row in rows for key in DIMENSION_KEYS)
    assert set(DIMENSION_KEYS).issubset(set(rows[0]))


# -- ingestion --------------------------------------------------------------
def test_valid_scores_are_ingested_for_two_reviewers() -> None:
    rows = [
        {"blind_id": "R001", "reviewer": "tomi", **{d: "3" for d in DIMENSION_KEYS}},
        {"blind_id": "R001", "reviewer": "second", **{d: "3" for d in DIMENSION_KEYS}},
    ]
    scores, problems = ingest_scores(rows, valid_ids={"R001"})

    assert problems == []
    assert len(scores) == 2


def test_an_out_of_range_score_is_a_problem_not_a_clamp() -> None:
    rows = [{"blind_id": "R001", "reviewer": "tomi", "coverage": "9"}]
    scores, problems = ingest_scores(rows, valid_ids={"R001"})

    assert scores == []
    assert any("outside 0–4" in problem for problem in problems)


def test_an_unknown_blind_id_is_rejected() -> None:
    rows = [{"blind_id": "R999", "reviewer": "tomi", "coverage": "3"}]
    _scores, problems = ingest_scores(rows, valid_ids={"R001"})

    assert any("not in this sample" in problem for problem in problems)


def test_a_single_reviewer_is_reported_as_incomplete() -> None:
    rows = [{"blind_id": "R001", "reviewer": "tomi", "coverage": "3"}]
    _scores, problems = ingest_scores(rows, valid_ids={"R001"}, reviewers_expected=2)

    assert any("fewer than 2 reviewers" in problem for problem in problems)


# -- reliability ------------------------------------------------------------
def test_one_reviewer_cannot_produce_agreement() -> None:
    result = agreement([ReviewScore("R001", "tomi", {"coverage": 3})], dimension="coverage")

    assert result["reliable"] is False
    assert result["reason"] == "agreement needs exactly two reviewers"


def test_perfect_agreement_is_kappa_one() -> None:
    scores = [
        ReviewScore("R001", "a", {"coverage": 3}),
        ReviewScore("R001", "b", {"coverage": 3}),
        ReviewScore("R002", "a", {"coverage": 4}),
        ReviewScore("R002", "b", {"coverage": 4}),
    ]
    result = agreement(scores, dimension="coverage")

    assert result["percent_agreement"] == 1.0
    assert result["cohen_kappa"] == 1.0
    assert result["reliable"] is True


def test_systematic_disagreement_is_not_reliable() -> None:
    scores = [
        ReviewScore("R001", "a", {"evidence_accuracy": 4}),
        ReviewScore("R001", "b", {"evidence_accuracy": 0}),
        ReviewScore("R002", "a", {"evidence_accuracy": 4}),
        ReviewScore("R002", "b", {"evidence_accuracy": 1}),
    ]
    result = agreement(scores, dimension="evidence_accuracy")

    assert result["reliable"] is False
    assert result["cohen_kappa"] < 0.4


# -- record -----------------------------------------------------------------
def test_the_record_states_that_a_single_reviewer_sample_is_not_publishable() -> None:
    scores = [ReviewScore("R001", "tomi", {"coverage": 3})]
    record = review_record(
        manifest={"size": 1, "seed": 1}, scores=scores, problems=[], reviewers_expected=1
    )

    assert record["publishable"] is False
    assert any("single-reviewer" in caveat for caveat in record["summary"]["caveats"])


def test_a_clean_two_reviewer_record_is_publishable() -> None:
    scores = [
        ReviewScore("R001", "a", {"coverage": 3}),
        ReviewScore("R001", "b", {"coverage": 3}),
    ]
    record = review_record(manifest={"size": 1, "seed": 1}, scores=scores, problems=[])

    assert record["publishable"] is True
    assert record["rubric_version"] == RUBRIC_VERSION
    assert record["summary"]["means"]["coverage"] == 3.0


def test_validation_problems_block_publication() -> None:
    record = review_record(
        manifest={"size": 1, "seed": 1},
        scores=[
            ReviewScore("R001", "a", {"coverage": 3}),
            ReviewScore("R001", "b", {"coverage": 3}),
        ],
        problems=["line 2: R001 is not in this sample"],
    )

    assert record["publishable"] is False


# -- persistence -------------------------------------------------------------
class _Collection:
    """The tiny slice of the Mongo collection API the repository uses."""

    def __init__(self) -> None:
        self.docs: dict[tuple[str, str], dict] = {}
        self.indexes: list[object] = []

    def create_index(self, keys, **kwargs) -> None:
        self.indexes.append((keys, kwargs))

    def update_one(self, query, update, upsert=False) -> None:
        key = (query["project_id"], query["review_id"])
        existing = self.docs.get(key)
        if existing is None:
            if not upsert:
                return
            existing = {**query}
            existing.update(update.get("$setOnInsert") or {})
        existing.update(update.get("$set") or {})
        self.docs[key] = existing

    def find_one(self, query):
        return self.docs.get((query["project_id"], query["review_id"]))


def _stored_record(*, created_at: str = "2026-11-30T12:00:00+00:00") -> dict:
    scores = [
        ReviewScore("R001", "a", {"coverage": 3}),
        ReviewScore("R001", "b", {"coverage": 3}),
    ]
    return review_record(
        manifest={"size": 1, "seed": 1, "manifest_sha256": "a" * 64},
        scores=scores,
        problems=[],
        created_at=__import__("datetime").datetime.fromisoformat(created_at),
    )


def test_review_id_is_derived_from_the_sample_not_the_clock() -> None:
    first = _stored_record(created_at="2026-11-30T12:00:00+00:00")
    second = _stored_record(created_at="2026-11-30T13:00:00+00:00")
    other = review_record(
        manifest={"size": 1, "seed": 2, "manifest_sha256": "b" * 64},
        scores=[ReviewScore("R001", "a", {"coverage": 3})],
        problems=[],
    )

    assert first["review_id"] == second["review_id"] == review_id(first["sample"])
    assert other["review_id"] != first["review_id"]


def test_saving_the_same_sample_twice_updates_one_record_and_keeps_created_at() -> None:
    collection = _Collection()
    repository = ReviewRepository(collection)
    repository.ensure_indexes()

    first = repository.save(_stored_record())
    second = repository.save(_stored_record(created_at="2026-11-30T14:00:00+00:00"))

    assert first["review_id"] == second["review_id"]
    assert len(collection.docs) == 1
    stored = repository.get(first["review_id"])
    assert stored is not None
    assert stored["created_at"] == "2026-11-30T12:00:00+00:00"
    assert stored["summary"]["means"]["coverage"] == 3.0
    assert len(collection.indexes) == 2


def test_repository_refuses_a_foreign_project() -> None:
    repository = ReviewRepository(_Collection())
    record = {**_stored_record(), "project_id": "ep24"}
    try:
        repository.save(record)
    except ValueError as exc:
        assert "AI26" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("a foreign project was written to the AI26 review collection")


def test_summary_names_the_unreliable_dimensions() -> None:
    scores = [
        ReviewScore("R001", "a", {"counterevidence": 4}),
        ReviewScore("R001", "b", {"counterevidence": 0}),
        ReviewScore("R002", "a", {"counterevidence": 4}),
        ReviewScore("R002", "b", {"counterevidence": 1}),
    ]
    result = summary(scores)

    assert any("kappa below 0.4" in caveat for caveat in result["caveats"])
    assert result["reliability"]["counterevidence"]["reliable"] is False


def test_summary_says_when_the_second_reviewer_is_missing() -> None:
    result = summary([ReviewScore("R001", "tomi", {"coverage": 3})], reviewers_expected=2)

    assert any("2 are required" in caveat for caveat in result["caveats"])
