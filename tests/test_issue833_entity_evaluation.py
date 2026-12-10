"""#833: the evaluation the issue names, and the plugin step that uses it.

Synthetic entities, mentions and results throughout — the gold set is a researcher's instrument and no
real data enters the public repository.
"""

from __future__ import annotations

import pytest
from analytical_strategies.political_science.linking_step import (
    ResolutionSettings,
    graph_eligible,
    resolve_entities,
)

from laclaugpt_data_analysis.stage3.political_science.entities import (
    EntityRecord,
    EntityRegistry,
    Mention,
)
from laclaugpt_data_analysis.stage3.political_science.evaluation import (
    evaluate,
    score_links,
    score_spans,
    summarise,
)
from laclaugpt_data_analysis.stage3.political_science.linking import Candidate, LinkResult

TEXT = "Sanna Marin ja Petteri Orpo puhuivat eduskunnassa."


def _mention(mention_id: str, surface: str, start: int) -> Mention:
    return Mention(
        mention_id=mention_id,
        surface=surface,
        start=start,
        end=start + len(surface),
        language="fi",
        source_id="src-1",
        source_revision="rev-1",
    )


def _registry() -> EntityRegistry:
    registry = EntityRegistry(project_id="ai26")
    registry.add(
        EntityRecord(
            entity_id="person:sanna_marin",
            entity_type="person",
            jurisdiction="fi",
            preferred_name="Sanna Marin",
            aliases=("Marin",),
            review_status="approved",
        )
    )
    registry.add(
        EntityRecord(
            entity_id="person:petteri_orpo",
            entity_type="person",
            jurisdiction="fi",
            preferred_name="Petteri Orpo",
            aliases=("Orpo",),
            review_status="approved",
        )
    )
    return registry


# ------------------------------------------------------------------ spans


def test_exact_spans_are_counted_exactly() -> None:
    gold = [_mention("g1", "Sanna Marin", 0), _mention("g2", "Petteri Orpo", 16)]
    predicted = [_mention("p1", "Sanna Marin", 0)]
    score = score_spans(gold, predicted, mode="exact")
    assert (score.true_positives, score.false_positives, score.false_negatives) == (1, 0, 1)
    assert score.precision == 1.0 and score.recall == 0.5


def test_overlap_mode_separates_boundary_error_from_a_missed_entity() -> None:
    gold = [_mention("g1", "Sanna Marin", 0)]
    predicted = [_mention("p1", "Sanna Mari", 0)]
    assert score_spans(gold, predicted, mode="exact").true_positives == 0
    assert score_spans(gold, predicted, mode="overlap").true_positives == 1


def test_an_extra_span_is_a_false_positive_not_a_silent_match() -> None:
    gold = [_mention("g1", "Sanna Marin", 0)]
    predicted = [_mention("p1", "Sanna Marin", 0), _mention("p2", "eduskunnassa", 34)]
    score = score_spans(gold, predicted)
    assert score.false_positives == 1 and score.precision == 0.5


def test_an_unknown_span_mode_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown span mode"):
        score_spans([], [], mode="fuzzy")  # type: ignore[arg-type]


# ------------------------------------------------------------------ links


def _result(
    mention_id: str, entity_id: str | None, method: str, *, review: bool = False
) -> LinkResult:
    return LinkResult(
        mention_id,
        entity_id,
        method,
        requires_review=review,
        candidates=(Candidate("x", "x", 0.5),),
    )


def test_link_precision_is_over_linked_and_recall_over_gold_entities() -> None:
    gold = {"m1": "person:sanna_marin", "m2": "person:petteri_orpo", "m3": None}
    results = [
        _result("m1", "person:sanna_marin", "exact"),
        _result("m2", None, "abstained"),
        _result("m3", None, "nil"),
    ]
    report = score_links(gold, results)
    assert report.precision == 1.0
    assert report.recall == 0.5, "one gold entity was abstained on"
    assert report.abstained == 1 and report.nil == 1
    assert report.coverage == pytest.approx(1 / 3, abs=1e-3)


def test_a_wrong_link_is_a_false_merge_named_by_mention() -> None:
    gold = {"m1": "person:sanna_marin"}
    report = score_links(gold, [_result("m1", "person:petteri_orpo", "fuzzy")])
    assert report.wrong == 1 and report.precision == 0.0
    assert report.false_merge_mentions == ("m1",)


def test_a_mention_gold_leaves_unknown_rewards_abstention_and_punishes_a_link() -> None:
    gold = {"m1": None}
    abstained = score_links(gold, [_result("m1", None, "abstained")])
    linked = score_links(gold, [_result("m1", "person:sanna_marin", "exact")])
    assert abstained.abstained == 1 and abstained.wrong == 0
    assert linked.wrong == 1 and linked.false_merge_mentions == ("m1",)


def test_one_gold_entity_split_across_two_identities_is_reported() -> None:
    gold = {"m1": "person:sanna_marin", "m2": "person:sanna_marin"}
    results = [
        _result("m1", "person:sanna_marin", "exact"),
        _result("m2", "person:marin_s", "fuzzy"),
    ]
    report = score_links(gold, results)
    assert report.false_splits, "the same person under two ids must be visible"
    assert report.false_splits["person:sanna_marin"] == ("person:marin_s", "person:sanna_marin")


def test_a_gold_mention_with_no_result_is_a_miss_not_an_absence() -> None:
    gold = {"m1": "person:sanna_marin", "m2": "person:petteri_orpo"}
    report = score_links(gold, [_result("m1", "person:sanna_marin", "exact")])
    assert report.missed == 1 and report.recall == 0.5


def test_results_for_mentions_outside_the_gold_set_are_refused() -> None:
    with pytest.raises(ValueError, match="absent from the gold set"):
        score_links({"m1": None}, [_result("m2", "person:x", "exact")])


def test_review_workload_is_counted() -> None:
    gold = {"m1": None}
    report = score_links(gold, [_result("m1", "person:sanna_marin", "fuzzy", review=True)])
    assert report.review_workload == 1


# ------------------------------------------------------------------ combined


def test_the_combined_report_states_a_verdict_from_the_numbers() -> None:
    gold_mentions = [_mention("g1", "Sanna Marin", 0), _mention("g2", "Petteri Orpo", 16)]
    predicted = [_mention("g1", "Sanna Marin", 0), _mention("g2", "Petteri Orpo", 16)]
    gold_links = {"g1": "person:sanna_marin", "g2": "person:petteri_orpo"}
    results = [
        _result("g1", "person:sanna_marin", "exact"),
        _result("g2", "person:petteri_orpo", "exact"),
    ]
    report = evaluate(
        gold_mentions=gold_mentions,
        predicted_mentions=predicted,
        gold_links=gold_links,
        results=results,
    )
    assert report["spans"]["f1"] == 1.0  # type: ignore[index]
    assert report["links"]["recall"] == 1.0  # type: ignore[index]
    assert "no disqualifying pattern" in report["verdict"]


def test_summarise_counts_by_method_without_judging() -> None:
    counts = summarise([_result("m1", "a", "exact"), _result("m2", None, "abstained")])
    assert counts == {"exact": 1.0, "abstained": 1.0}


# ------------------------------------------------------------------ plugin step


def test_the_step_extracts_nothing_when_disabled() -> None:
    records = resolve_entities(
        TEXT,
        project_id="ai26",
        registry=_registry(),
        settings=ResolutionSettings(enabled=False),
        source_id="src-1",
        source_revision="rev-1",
        language="fi",
    )
    assert records == []


def test_the_step_extracts_nothing_without_a_registry() -> None:
    records = resolve_entities(
        TEXT,
        project_id="ai26",
        registry=None,
        settings=ResolutionSettings(enabled=True),
        source_id="src-1",
        source_revision="rev-1",
        language="fi",
    )
    assert records == []


def test_the_step_links_an_approved_alias_and_keeps_provenance() -> None:
    records = resolve_entities(
        TEXT,
        project_id="ai26",
        registry=_registry(),
        settings=ResolutionSettings(enabled=True, min_score=0.8, min_margin=0.0),
        source_id="src-1",
        source_revision="rev-1",
        language="fi",
        evidence_id="ev-1",
    )
    linked = {r.mention.surface: r for r in records}
    assert "Sanna Marin" in linked
    assert linked["Sanna Marin"].entity_id == "person:sanna_marin"
    assert linked["Sanna Marin"].provenance.producer == "alias-ruler"
    assert linked["Sanna Marin"].provenance.config_digest.startswith("sha256:")
    assert linked["Sanna Marin"].review_status == "proposed"


def test_an_unmatched_name_is_not_linked_silently() -> None:
    text = "Joku Muu puhui asiasta."
    records = resolve_entities(
        text,
        project_id="ai26",
        registry=_registry(),
        settings=ResolutionSettings(enabled=True),
        source_id="src-1",
        source_revision="rev-1",
        language="fi",
    )
    assert all(record.entity_id is None for record in records)


def test_graph_eligibility_requires_review_by_default() -> None:
    records = resolve_entities(
        TEXT,
        project_id="ai26",
        registry=_registry(),
        settings=ResolutionSettings(enabled=True, min_score=0.8, min_margin=0.0),
        source_id="src-1",
        source_revision="rev-1",
        language="fi",
    )
    assert records, "the fixture must produce at least one record"
    assert graph_eligible(records, ResolutionSettings()) == [], (
        "proposed links must not reach the graph"
    )
    permissive = ResolutionSettings(require_reviewed_links_for_graph=False)
    assert graph_eligible(records, permissive), "explicitly permissive settings admit them"


def test_a_mention_without_a_source_revision_is_refused_by_the_producer() -> None:
    with pytest.raises(ValueError, match="source revision"):
        resolve_entities(
            TEXT,
            project_id="ai26",
            registry=_registry(),
            settings=ResolutionSettings(enabled=True),
            source_id="src-1",
            source_revision="",
            language="fi",
        )


def test_a_registry_scoped_to_another_project_is_refused() -> None:
    with pytest.raises(Exception, match="project"):
        resolve_entities(
            TEXT,
            project_id="ep24",
            registry=_registry(),
            settings=ResolutionSettings(enabled=True),
            source_id="src-1",
            source_revision="rev-1",
            language="fi",
        )
