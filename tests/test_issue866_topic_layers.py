"""#866: three vocabularies, three products, and instruments that can abstain.

The tests exist because the failure modes here are quiet ones: a classifier's code becoming a theoretical
claim, an absent model being read as "no topics", a translation silently treated as original text, a
timeline entry without a date, a map point without coordinates.
"""

from __future__ import annotations

import pytest
from multimodality.nlp_instruments import (
    DEFAULT_MANIFESTO_MODEL,
    InstrumentUnavailable,
    ManifestoClassifier,
    NewsSentimentBaseline,
    Outcome,
    Translator,
    compare_sentiments,
)
from multimodality.topic_layers import (
    FUZZY_THRESHOLD,
    AuthorFacts,
    ManifestoTopic,
    MapPoint,
    MetadataFacts,
    Signifier,
    TimelineEntry,
    author_facts,
    enrich_topic,
    hashtag_candidates,
    match_signifier,
    project_graph,
    project_map,
    project_timeline,
    projection_report,
)

APPROVED = {
    "sig.immigration": ["immigration", "migration", "maahanmuutto"],
    "sig.ai": ["artificial intelligence", "tekoäly", "AI"],
}


# ---- the three layers stay apart ---------------------------------------------------------------


def test_a_manifesto_code_can_never_carry_a_discursive_role() -> None:
    topic = ManifestoTopic(
        code="601",
        label_en="Economy",
        score=0.91,
        model=DEFAULT_MANIFESTO_MODEL,
        vocabulary_version="56policy-2024-1-1",
    )
    assert topic.role is None
    assert topic.role_basis == "manifesto_code_is_not_a_discursive_role"
    assert "comparison only" in topic.as_prompt_line()


def test_the_manifesto_record_carries_its_model_and_vocabulary_version() -> None:
    topic = ManifestoTopic(
        code="601", label_en="Economy", score=0.9, model="m", vocabulary_version="v"
    )
    assert topic.model and topic.vocabulary_version, (
        "a code without its instrument is not comparable"
    )


def test_an_llm_topic_records_a_match_without_becoming_the_signifier() -> None:
    topic = enrich_topic("immigration", APPROVED)
    assert topic.matched_signifier_id == "sig.immigration"
    assert topic.match_kind == "exact"
    assert "role still unassigned" in topic.as_prompt_line()


def test_an_alias_match_is_labelled_as_an_alias_not_as_an_exact_match() -> None:
    topic = enrich_topic("maahanmuutto", APPROVED)
    assert (topic.matched_signifier_id, topic.match_kind) == ("sig.immigration", "alias")


def test_an_unmatched_topic_stays_open_instead_of_being_forced() -> None:
    topic = enrich_topic("municipal drainage", APPROVED)
    assert topic.matched_signifier_id is None
    assert topic.match_kind == "none"
    assert "open label" in topic.as_prompt_line()


def test_a_near_miss_below_the_threshold_is_not_offered() -> None:
    signifier_id, kind, score = match_signifier("immigrashun", APPROVED)
    assert score < FUZZY_THRESHOLD
    assert (signifier_id, kind) == (None, "none")


def test_a_clear_misspelling_above_the_threshold_is_offered_as_fuzzy() -> None:
    signifier_id, kind, score = match_signifier("immigratio", APPROVED)
    assert signifier_id == "sig.immigration"
    assert kind == "fuzzy"
    assert score >= FUZZY_THRESHOLD


def test_a_signifier_without_approval_has_no_role() -> None:
    signifier = Signifier(form="the blob", form_kind="source_words")
    assert signifier.approved_id is None
    assert "candidate for addition" in signifier.as_prompt_line()


def test_an_approved_signifier_is_offered_with_a_candidate_role_only() -> None:
    signifier = Signifier(
        form="immigration",
        form_kind="source_words",
        approved_id="sig.immigration",
        role_candidate="empty",
    )
    assert "role candidate: empty" in signifier.as_prompt_line()


# ---- hashtags ----------------------------------------------------------------------------------


def test_a_hashtag_is_read_both_ways_and_asserted_neither_way() -> None:
    (tag,) = hashtag_candidates(["#maahanmuutto"], APPROVED)
    assert tag.as_topic.matched_signifier_id == "sig.immigration"
    assert tag.as_signifier.approved_id == "sig.immigration"
    assert "signifier sig.immigration" in tag.as_prompt_line()


def test_an_unknown_hashtag_is_a_candidate_only() -> None:
    (tag,) = hashtag_candidates(["#randomthing"], APPROVED)
    assert tag.as_topic.matched_signifier_id is None
    assert tag.as_signifier.approved_id is None
    assert "candidate only" in tag.as_prompt_line()


def test_a_separate_hashtag_list_can_be_supplied() -> None:
    (tag,) = hashtag_candidates(
        ["#vaalit2027"], APPROVED, approved_hashtags={"tag.elections": ["vaalit2027"]}
    )
    assert tag.as_signifier.approved_id == "tag.elections"


def test_blank_hashtags_are_ignored() -> None:
    assert hashtag_candidates(["#", "   "], APPROVED) == []


# ---- the author --------------------------------------------------------------------------------


def test_an_approved_author_is_named() -> None:
    facts = author_facts("Petrus Pennanen", ["Petrus Pennanen"])
    assert facts.rendered == "Petrus Pennanen"
    assert facts.actor_kind == "person"
    assert facts.disposition == "public_role"


def test_an_unknown_author_is_anonymised() -> None:
    facts = author_facts("matti_85", ["Petrus Pennanen"])
    assert facts.rendered.startswith("anon:")
    assert facts.disposition == "grassroots"
    assert "matti_85" not in facts.rendered


def test_an_organisational_account_is_not_a_person() -> None:
    facts = author_facts("kokoomus", [], organization=True)
    assert facts.actor_kind == "organization"
    assert facts.rendered == "kokoomus", "an organisation's channel speaks for the organisation"


# ---- three products ----------------------------------------------------------------------------


def _author() -> AuthorFacts:
    return author_facts("Petrus Pennanen", ["Petrus Pennanen"])


def test_the_basic_graph_is_author_post_and_keeps_the_evidence() -> None:
    triples = project_graph(
        author=_author(),
        post_id="post:1",
        entities=[("ORG", "Kokoomus")],
        signifiers=[
            Signifier(
                form="immigration",
                form_kind="source_words",
                approved_id="sig.immigration",
                evidence_ids=("ev1",),
            )
        ],
    )
    predicates = {triple.predicate for triple in triples}
    assert predicates == {"posted", "mentions_ORG", "uses_signifier"}
    assert triples[0].as_rdf_like() == ("Petrus Pennanen", "posted", "post:1")


def test_a_post_without_a_date_is_not_a_timeline_entry() -> None:
    metadata = MetadataFacts(published_at="")
    assert project_timeline(metadata, label="post:1") is None
    entry = TimelineEntry(date="", label="post:1")
    assert entry.validate() == ["a timeline entry without a date is a mention, not an entry"]


def test_a_dated_post_becomes_a_timeline_entry() -> None:
    entry = project_timeline(MetadataFacts(published_at="2026-12-10T06:00:00Z"), label="post:1")
    assert entry is not None and entry.date.startswith("2026-12-10")


def test_a_place_without_coordinates_is_not_a_map_point() -> None:
    assert project_map(MetadataFacts(location_name="Helsinki"), label="post:1") is None


def test_coordinates_produce_a_map_point() -> None:
    point = project_map(
        MetadataFacts(location_name="Helsinki", latitude=60.17, longitude=24.94), label="post:1"
    )
    assert isinstance(point, MapPoint)
    assert (point.latitude, point.longitude) == (60.17, 24.94)


def test_the_projection_report_says_what_is_missing() -> None:
    report = projection_report(graph=[], timeline=None, point=None)
    assert report["graph_triples"] == 0
    assert len(report["missing"]) == 2


# ---- instruments abstain instead of pretending --------------------------------------------------


def test_an_unavailable_instrument_says_so_and_cannot_be_required() -> None:
    outcome = Outcome("unavailable", "transformers is not installed")
    assert not outcome.ok
    with pytest.raises(InstrumentUnavailable):
        outcome.require()


def test_the_manifesto_classifier_reports_the_missing_dependency() -> None:
    classifier = ManifestoClassifier()
    outcome = classifier.classify("Maahanmuutto on tärkeä aihe.")
    assert outcome.status in {"unavailable", "ok"}
    if outcome.status == "unavailable":
        assert "transformers" in outcome.reason


def test_the_manifesto_classifier_refuses_empty_text_with_a_different_reason() -> None:
    assert ManifestoClassifier().classify("   ").status == "empty"


def test_translation_is_disabled_by_default_and_says_why() -> None:
    outcome = Translator().translate("Maahanmuutto on tärkeä aihe.")
    assert outcome.status == "unavailable"
    assert "disabled" in outcome.reason


def test_translation_refuses_empty_text() -> None:
    assert Translator(enabled=True).translate("  ").status == "empty"


def test_news_sentiment_reports_absence_rather_than_neutrality() -> None:
    outcome = NewsSentimentBaseline().analyse("The EU is destroying our country.")
    assert outcome.status in {"unavailable", "ok"}
    if outcome.status == "unavailable":
        assert "NewsSentiment" in outcome.reason


# ---- comparison --------------------------------------------------------------------------------


class _LLM:
    def __init__(self, target_id: str, polarity: str) -> None:
        self.target_id, self.polarity = target_id, polarity


class _Base:
    def __init__(self, target: str, polarity: str) -> None:
        self.target, self.polarity = target, polarity


def test_matching_targets_are_compared() -> None:
    agreements, unpaired = compare_sentiments(
        [_LLM("entity:eu", "negative")], [_Base("entity:eu", "negative")]
    )
    assert agreements[0].agree is True
    assert unpaired == []


def test_a_disagreement_is_reported_not_averaged() -> None:
    agreements, _ = compare_sentiments(
        [_LLM("entity:eu", "negative")], [_Base("entity:eu", "neutral")]
    )
    assert agreements[0].agree is False


def test_unpaired_items_are_listed_not_guessed() -> None:
    agreements, unpaired = compare_sentiments(
        [_LLM("entity:eu", "negative"), _LLM("entity:nato", "positive")],
        [_Base("entity:eu", "negative")],
    )
    assert len(agreements) == 1
    assert any("nato" in note for note in unpaired)


def test_a_baseline_without_an_llm_counterpart_is_listed() -> None:
    _, unpaired = compare_sentiments([], [_Base("entity:eu", "negative")])
    assert any("no LLM counterpart" in note for note in unpaired)
