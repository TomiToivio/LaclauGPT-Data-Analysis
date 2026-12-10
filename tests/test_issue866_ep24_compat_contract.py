"""#866: the review-only EP24-compatible Stage 0-1 contract enforces its own rules.

These tests exist because every rule in the contract is one that would be expensive to retrofit: privacy as a
default, dates that are never invented, abstention as a value, candidates that are never blended, and a language
policy that keeps AI26 narrow without filtering EP24.

No prompt is executed and no stage is activated: the module is inert until a reviewer wires it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from laclaugpt_data_analysis.ep24_compat import (
    SCHEMA_VERSION,
    EventReference,
    Mention,
    Span,
    Stage0Envelope,
    Stage1Reconciled,
    TargetedSentiment,
    TopicSignal,
)

BASE = {
    "project_id": "ep24",
    "source_id": "src-1",
    "input_sha256": "0" * 64,
    "language": "bg",
    "language_confidence": 0.91,
}


def test_span_must_be_ordered():
    with pytest.raises(ValidationError):
        Span(start=10, end=10)


def test_ai26_rejects_a_language_outside_english_and_finnish():
    with pytest.raises(ValidationError, match="allows"):
        Stage0Envelope(**{**BASE, "project_id": "ai26"})


def test_ep24_accepts_every_language():
    for code in ("bg", "hr", "hu", "pt", "sv", "de"):
        assert Stage0Envelope(**{**BASE, "language": code}).language == code


def test_an_unavailable_model_is_recorded_not_hidden():
    envelope = Stage0Envelope(**BASE, model_unavailable=True, model="gemma4:e2b")
    assert envelope.model_unavailable is True
    with pytest.raises(ValidationError):
        Stage0Envelope(**BASE, model_unavailable=True)


def test_anonymous_is_the_default_and_forbids_naming():
    anonymous = Mention(
        surface="a local activist",
        span=Span(start=0, end=14),
        type_id="person",
        type_source="spacy_label",
    )
    assert anonymous.privacy_class is None, "privacy_class is not asserted by omission"

    with pytest.raises(ValidationError, match="anonymous"):
        Mention(
            surface="a local activist",
            span=Span(start=0, end=14),
            type_id="person",
            type_source="spacy_label",
            privacy_class="anonymous",
            display_name="Real Name",
        )


def test_a_public_figure_needs_an_approved_basis():
    with pytest.raises(ValidationError, match="approved roster"):
        Mention(
            surface="the minister",
            span=Span(start=0, end=11),
            type_id="person",
            type_source="spacy_label",
            privacy_class="public_figure",
        )


def test_a_resolved_mention_must_name_the_entity_it_resolved_to():
    with pytest.raises(ValidationError, match="canonical id"):
        Mention(
            surface="minister",
            span=Span(start=0, end=8),
            type_id="person",
            type_source="alias_registry",
            resolution="resolved",
        )


def test_ambiguity_is_recorded_rather_than_guessed():
    with pytest.raises(ValidationError, match="two candidates"):
        Mention(
            surface="the ministry",
            span=Span(start=0, end=12),
            type_id="organisation",
            type_source="alias_registry",
            resolution="ambiguous",
        )


def test_a_matched_topic_must_quote_its_evidence():
    with pytest.raises(ValidationError, match="quote"):
        TopicSignal(signifier_id="artificial intelligence", status="matched")


def test_a_non_neutral_sentiment_must_quote_its_evidence():
    with pytest.raises(ValidationError, match="quote"):
        TargetedSentiment(target_type="party", polarity=-1)


def test_an_abstained_sentiment_must_say_why_and_stay_neutral():
    with pytest.raises(ValidationError, match="why"):
        TargetedSentiment(abstained=True)
    ok = TargetedSentiment(
        abstained=True, abstention_reason="no evaluative language about the target"
    )
    assert ok.polarity == 0


def test_a_date_without_a_basis_is_an_invented_date():
    with pytest.raises(ValidationError, match="invented"):
        EventReference(label="the summit", date="2026-03-01")


def test_geocoding_is_deferred_to_the_spatial_strategy():
    event = EventReference(label="the summit", place="Sofia")
    assert event.geocode is None, "Stage 0 must not carry coordinates"


def test_the_schema_serialises_and_round_trips():
    envelope = Stage0Envelope(
        **BASE,
        mentions=[
            Mention(
                surface="Министерският съвет",
                span=Span(start=0, end=20),
                type_id="organisation",
                type_source="spacy_label",
            )
        ],
        topics=[TopicSignal(signifier_id="artificial intelligence", status="not_matched")],
    )
    payload = json.loads(envelope.model_dump_json())
    assert Stage0Envelope(**payload) == envelope
    assert payload["schema_version"] == SCHEMA_VERSION


def test_stage1_references_stage0_by_hash_and_never_edits_it():
    reconciled = Stage1Reconciled(source_id="src-1", stage0_input_sha256="0" * 64)
    assert "mentions" in reconciled.model_dump()
    assert not hasattr(reconciled, "rewrite_stage0")


def test_no_new_ontology_vocabulary_is_imported():
    """#228: no new ontology imports. The contract uses plain strings, not an imported vocabulary."""
    source = Path(__file__).resolve().parents[1] / "src" / "laclaugpt_data_analysis" / "ep24_compat"
    text = "\n".join(path.read_text(encoding="utf-8") for path in source.glob("*.py"))
    for forbidden in ("from rdflib", "import owlready2", "skos:", "schema.org", "prov:"):
        assert forbidden not in text, f"unexpected vocabulary import: {forbidden}"


def test_the_module_is_not_wired_into_the_live_stage0_runner():
    """Review-only means inert: nothing in stage0 imports this module."""
    stage0 = Path(__file__).resolve().parents[1] / "src" / "laclaugpt_data_analysis" / "stage0"
    for path in stage0.glob("*.py"):
        assert "ep24_compat" not in path.read_text(encoding="utf-8")


def test_prompts_are_drafts_and_say_so():
    prompts = (
        Path(__file__).resolve().parents[1] / "src" / "laclaugpt_data_analysis" / "prompts" / "ai26"
    )
    drafts = sorted(prompts.glob("ep24_compat_*.md"))
    assert drafts, "the review needs the drafted prompts, not only the schema"
    for path in drafts:
        assert re.search(r"STATUS: (DRAFT|INACTIVE)", path.read_text(encoding="utf-8")), path.name
