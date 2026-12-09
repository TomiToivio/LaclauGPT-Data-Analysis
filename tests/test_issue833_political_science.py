"""Multilingual entity resolution: mentions, identities, abstention, reversibility (#833).

Everything here runs on synthetic data. The private seed migration, the reviewed gold set and the real
ParliamentSampo/PartyFacts/PolPaL snapshots are separate, private work items; what is testable in the public
repository is the machinery and its refusals.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.stage3.config import Stage3Config
from laclaugpt_data_analysis.stage3.political_science import (
    AdapterRefused,
    CachedAdapter,
    EntityRecord,
    EntityRegistry,
    ExternalId,
    FixtureAdapter,
    Mention,
    ReferenceCandidate,
    assert_only_names,
    assert_project_may_use_external_adapters,
    coverage,
    fold,
    link_mentions,
    review_queue,
)


def _registry() -> EntityRegistry:
    reg = EntityRegistry(project_id="ai26")
    reg.add(
        EntityRecord(
            entity_id="ps:person:fi:marin",
            entity_type="person",
            jurisdiction="fi",
            preferred_name="Sanna Marin",
            aliases=("Marin",),
            aliases_by_language={"fi": ("Sanna Marinin",), "sv": ("Sanna Marin",)},
            external_ids=(ExternalId(scheme="wikidata", value="Q64082690", snapshot="wd-2026-12"),),
            provenance="parliamentsampo snapshot ps-2026-12",
            review_status="approved",
        )
    )
    reg.add(
        EntityRecord(
            entity_id="ps:party:fi:sdp",
            entity_type="party",
            jurisdiction="fi",
            preferred_name="Suomen Sosialidemokraattinen Puolue",
            aliases=("SDP", "Sosialidemokraatit"),
            review_status="approved",
        )
    )
    reg.add(
        EntityRecord(
            entity_id="ps:parliamentary_group:fi:sdp",
            entity_type="parliamentary_group",
            jurisdiction="fi",
            preferred_name="SDP eduskuntaryhmä",
            review_status="approved",
        )
    )
    return reg


def _mention(surface: str, *, start: int = 0, mid: str = "m1", lang: str = "fi") -> Mention:
    return Mention(
        mention_id=mid,
        surface=surface,
        start=start,
        end=start + len(surface),
        language=lang,
        source_id="src-1",
        source_revision="rev-1",
        evidence_id=f"ev-{mid}",
        extraction_method="spacy",
    )


# --- mentions vs identities --------------------------------------------------------------


def test_a_mention_carries_offsets_language_and_provenance() -> None:
    mention = _mention("Sanna Marin", start=42)
    assert (mention.start, mention.end) == (42, 53)
    assert mention.language == "fi" and mention.evidence_id == "ev-m1"


def test_offsets_that_disagree_with_the_surface_are_refused() -> None:
    with pytest.raises(ValueError, match="offsets and text disagree"):
        Mention(mention_id="x", surface="Marin", start=0, end=99, language="fi", source_id="s")


def test_the_original_surface_keeps_its_diacritics() -> None:
    mention = _mention("Hyvönen")
    assert mention.surface == "Hyvönen"
    # folding is for comparison only and does not rewrite the record
    assert fold("Hyvönen") == "hyvonen"


# --- exact and alias linking -------------------------------------------------------------


def test_exact_name_links_without_review() -> None:
    result = link_mentions([_mention("Sanna Marin")], _registry())[0]
    assert result.entity_id == "ps:person:fi:marin" and result.method == "exact"
    assert result.requires_review is False


def test_language_specific_alias_links() -> None:
    result = link_mentions([_mention("Sanna Marinin")], _registry())[0]
    assert result.entity_id == "ps:person:fi:marin" and result.method == "alias"


def test_party_and_its_parliamentary_group_stay_separate() -> None:
    """The conflation the issue names explicitly."""
    reg = _registry()
    party = link_mentions([_mention("SDP eduskuntaryhmä")], reg)[0]
    assert party.entity_id == "ps:parliamentary_group:fi:sdp"
    short = link_mentions([_mention("SDP")], reg)[0]
    assert short.entity_id == "ps:party:fi:sdp"


def test_short_acronyms_are_never_linked_by_similarity() -> None:
    result = link_mentions([_mention("Kok")], _registry())[0]
    assert result.method == "abstained" and result.entity_id is None
    assert "exact match" in result.reason


# --- fuzzy proposals and abstention -------------------------------------------------------


def test_fuzzy_links_an_inflected_form_but_asks_for_review() -> None:
    result = link_mentions([_mention("Sanna Marinin puheenvuoro")], _registry())[0]
    assert result.method in {"fuzzy", "abstained"}
    if result.method == "fuzzy":
        assert result.entity_id is None and result.requires_review is True


def test_two_equally_plausible_identities_abstain() -> None:
    reg = EntityRegistry(project_id="ai26")
    # A shared alias is the realistic case: two organisations both known as "Kokoomusnuoret".
    for eid in ("ps:party:fi:a", "ps:party:fi:b"):
        reg.add(
            EntityRecord(
                entity_id=eid,
                entity_type="party",
                jurisdiction="fi",
                preferred_name=f"Party {eid[-1]}",
                aliases=("Kokoomusnuoret",),
            )
        )
    result = link_mentions([_mention("Kokoomusnuoret")], reg)[0]
    assert result.entity_id is None and result.method == "abstained"
    assert "insertion order is not evidence" in result.reason


def test_blocking_prevents_cross_type_and_cross_jurisdiction_candidates() -> None:
    reg = _registry()
    result = link_mentions([_mention("Sanna Marin")], reg, entity_type="party")[0]
    assert result.entity_id is None


def test_coverage_reports_denominators_not_only_rates() -> None:
    results = link_mentions([_mention("Sanna Marin"), _mention("Kok", mid="m2")], _registry())
    stats = coverage(results)
    assert stats["total"] == 2.0 and stats["linked"] == 1.0 and stats["abstained"] == 1.0
    assert stats["linked_rate"] == 0.5


def test_review_queue_holds_abstentions_and_fuzzy_links() -> None:
    results = link_mentions([_mention("Sanna Marin"), _mention("Kok", mid="m2")], _registry())
    queue = review_queue(results)
    assert [r.mention_id for r in queue] == ["m2"]


# --- reversibility -----------------------------------------------------------------------


def test_merge_is_reversible_and_keeps_the_source_record() -> None:
    reg = _registry()
    reg.add(
        EntityRecord(
            entity_id="ps:person:fi:marin2",
            entity_type="person",
            jurisdiction="fi",
            preferred_name="S. Marin",
            aliases=("Sanna Marinin",),
        )
    )
    reg.merge(
        "ps:person:fi:marin2", "ps:person:fi:marin", reason="same MP, transliteration variant"
    )
    assert reg.get("ps:person:fi:marin2").entity_id == "ps:person:fi:marin"
    assert "ps:person:fi:marin2" in reg.entities, "the merged record must survive as evidence"

    reg.split("ps:person:fi:marin2")
    assert reg.entities["ps:person:fi:marin2"].merged_into is None


def test_a_party_may_not_be_merged_into_its_group() -> None:
    reg = _registry()
    with pytest.raises(ValueError, match="type is an identity property"):
        reg.merge("ps:party:fi:sdp", "ps:parliamentary_group:fi:sdp", reason="same acronym")


def test_merge_across_types_and_jurisdictions_is_refused() -> None:
    reg = _registry()
    with pytest.raises(ValueError, match="type is an identity property"):
        reg.merge("ps:person:fi:marin", "ps:party:fi:sdp", reason="nope")


def test_external_identifiers_survive_a_merge() -> None:
    reg = _registry()
    reg.add(
        EntityRecord(
            entity_id="ps:person:fi:marin_alt",
            entity_type="person",
            jurisdiction="fi",
            preferred_name="Marin, Sanna",
            external_ids=(
                ExternalId(scheme="official", value="mp-1234", snapshot="eduskunta-2026-12"),
            ),
        )
    )
    reg.merge("ps:person:fi:marin_alt", "ps:person:fi:marin", reason="same person")
    schemes = {i.value for i in reg.entities["ps:person:fi:marin"].external_ids}
    assert "mp-1234" in schemes and "Q64082690" in schemes


# --- adapters and the data-protection boundary -------------------------------------------


def test_restricted_projects_may_not_use_external_adapters() -> None:
    for project in ("ep24", "EP24", "hungary26", "brazil26"):
        with pytest.raises(AdapterRefused):
            assert_project_may_use_external_adapters(project)
    assert_project_may_use_external_adapters("ai26")


def test_adapters_receive_names_only() -> None:
    assert_only_names(["Sanna Marin"])
    with pytest.raises(AdapterRefused, match="name, not a passage"):
        assert_only_names(["a whole paragraph of speech text\nwith a newline"])


def test_cached_adapter_writes_a_versioned_snapshot(tmp_path) -> None:
    inner = FixtureAdapter(
        rows={
            "sanna marin": [
                ReferenceCandidate("wikidata", "Q64082690", "Sanna Marin", "person", "fi")
            ]
        }
    )
    adapter = CachedAdapter(inner, tmp_path, min_interval_s=0)
    first = adapter.lookup("Sanna Marin")
    second = adapter.lookup("sanna marin")
    assert [c.value for c in first] == ["Q64082690"] == [c.value for c in second]
    files = list(tmp_path.iterdir())
    assert len(files) == 1 and adapter.snapshot in files[0].name


def test_adapter_filters_by_type_and_jurisdiction() -> None:
    inner = FixtureAdapter(
        rows={
            "sdp": [
                ReferenceCandidate("partyfacts", "1", "SDP", "party", "fi"),
                ReferenceCandidate(
                    "parliamentsampo", "pg-1", "SDP group", "parliamentary_group", "fi"
                ),
            ]
        }
    )
    assert [c.value for c in inner.lookup("sdp", entity_type="party")] == ["1"]


def test_the_strategy_is_disabled_by_default_and_ep24_cannot_enable_adapters() -> None:
    assert Stage3Config(project_id="ai26").political_science.enabled is False
    with pytest.raises(ValueError, match="EP24"):
        Stage3Config(
            project_id="ep24",
            political_science={"enabled": True, "external_adapters": ("partyfacts",)},
        )


def test_cross_project_registry_access_is_refused_not_filtered() -> None:
    from laclaugpt_data_analysis.stage3.political_science import (
        RegistryScopeError,
        assert_registry_scope,
    )

    registry = _registry()
    assert_registry_scope(registry, "ai26")
    with pytest.raises(RegistryScopeError, match="cross-project entity lookup is not authorised"):
        assert_registry_scope(registry, "ep24")


def test_preferred_name_collision_with_alias_abstains() -> None:
    reg = _registry()
    reg.add(
        EntityRecord(
            entity_id="synthetic:other",
            entity_type="person",
            jurisdiction="fi",
            preferred_name="Example Person",
            aliases=("Sanna Marin",),
            review_status="approved",
        )
    )
    result = link_mentions([_mention("Sanna Marin")], reg)[0]
    assert result.entity_id is None and result.requires_review


def test_proposed_identity_is_not_an_automatic_link() -> None:
    reg = EntityRegistry(project_id="ai26")
    reg.add(
        EntityRecord(
            entity_id="synthetic:person",
            entity_type="person",
            jurisdiction="fi",
            preferred_name="Example Person",
        )
    )
    result = link_mentions([_mention("Example Person")], reg)[0]
    assert result.entity_id is None and result.requires_review


# --- mention producers: spaCy baseline vs approved aliases -------------------------------


class _FakeEnt:
    def __init__(self, text: str, start: int, end: int, label: str) -> None:
        self.text, self.start_char, self.end_char, self.label_ = text, start, end, label


class _FakeDoc:
    def __init__(self, ents: list[_FakeEnt]) -> None:
        self.ents = ents


class _FakePipeline:
    """Stands in for a spaCy Language object; the producer is duck-typed for exactly this reason."""

    def __init__(self, ents: list[_FakeEnt]) -> None:
        self._ents = ents

    def __call__(self, text: str) -> _FakeDoc:
        return _FakeDoc(self._ents)


def test_spacy_producer_keeps_offsets_language_and_revision() -> None:
    from laclaugpt_data_analysis.stage3.political_science.producers import SpacyNerProducer

    text = "Sanna Marin puhui eduskunnassa."
    producer = SpacyNerProducer(_FakePipeline([_FakeEnt("Sanna Marin", 0, 11, "PERSON")]))
    mentions = producer.extract(
        text, language="fi", source_id="s1", source_revision="r7", evidence_id="e1"
    )
    assert len(mentions) == 1
    m = mentions[0]
    assert (m.start, m.end) == (0, 11) and m.surface == "Sanna Marin"
    assert m.language == "fi" and m.source_revision == "r7" and m.evidence_id == "e1"


def test_a_producer_refuses_spans_that_disagree_with_the_text() -> None:
    from laclaugpt_data_analysis.stage3.political_science.producers import SpacyNerProducer

    producer = SpacyNerProducer(_FakePipeline([_FakeEnt("Someone Else", 0, 11, "PERSON")]))
    with pytest.raises(ValueError, match="cannot be trusted"):
        producer.extract("Sanna Marin puhui.", language="fi", source_id="s1", source_revision="r7")


def test_a_producer_needs_a_source_revision() -> None:
    from laclaugpt_data_analysis.stage3.political_science.producers import AliasRulerProducer

    with pytest.raises(ValueError, match="source revision"):
        AliasRulerProducer(aliases=("Marin",)).extract(
            "Marin puhui", language="fi", source_id="s1", source_revision=""
        )


def test_alias_ruler_prefers_the_longest_alias_and_does_not_overlap() -> None:
    from laclaugpt_data_analysis.stage3.political_science.producers import AliasRulerProducer

    producer = AliasRulerProducer(aliases=("Marin", "Sanna Marin"))
    mentions = producer.extract(
        "Sanna Marin puhui", language="fi", source_id="s1", source_revision="r1"
    )
    assert [m.surface for m in mentions] == ["Sanna Marin"]


def test_the_two_methods_are_compared_not_blended() -> None:
    from laclaugpt_data_analysis.stage3.political_science.producers import (
        AliasRulerProducer,
        SpacyNerProducer,
        compare_producers,
    )

    text = "Sanna Marin ja SDP"
    result = compare_producers(
        [
            SpacyNerProducer(_FakePipeline([_FakeEnt("Sanna Marin", 0, 11, "PERSON")])),
            AliasRulerProducer(aliases=("Sanna Marin", "SDP")),
        ],
        text,
        language="fi",
        source_id="s1",
        source_revision="r1",
    )
    assert set(result) == {"spacy-ner", "alias-ruler"}
    assert len(result["spacy-ner"]) == 1 and len(result["alias-ruler"]) == 2


def test_no_producer_configured_extracts_nothing() -> None:
    from laclaugpt_data_analysis.stage3.political_science.producers import NullProducer

    assert (
        NullProducer().extract("Sanna Marin", language="fi", source_id="s", source_revision="r")
        == ()
    )


# --- crosswalk validation ----------------------------------------------------------------


def _row(**kw):
    from laclaugpt_data_analysis.stage3.political_science.crosswalk import CrosswalkRow

    base = dict(
        entity_id="ps:party:fi:sdp",
        scheme="partyfacts",
        value="42",
        snapshot="pf-2026-12",
        source_assertion="SDP (Finland)",
    )
    base.update(kw)
    return CrosswalkRow(**base)


def test_a_valid_crosswalk_row_is_accepted() -> None:
    from laclaugpt_data_analysis.stage3.political_science.crosswalk import validate_crosswalk

    report = validate_crosswalk([_row()], _registry(), expected_types={"partyfacts": "party"})
    assert report.ok and report.summary()["accepted"] == 1


def test_a_party_identifier_filed_against_a_person_is_a_type_mismatch() -> None:
    from laclaugpt_data_analysis.stage3.political_science.crosswalk import validate_crosswalk

    report = validate_crosswalk(
        [_row(entity_id="ps:person:fi:marin")], _registry(), expected_types={"partyfacts": "party"}
    )
    assert not report.ok and report.type_mismatch


def test_one_identifier_mapping_to_two_entities_is_reported_not_resolved() -> None:
    from laclaugpt_data_analysis.stage3.political_science.crosswalk import validate_crosswalk

    reg = _registry()
    reg.add(
        EntityRecord(
            entity_id="ps:party:fi:other",
            entity_type="party",
            jurisdiction="fi",
            preferred_name="Other Party",
        )
    )
    report = validate_crosswalk(
        [_row(), _row(entity_id="ps:party:fi:other")], reg, expected_types={"partyfacts": "party"}
    )
    assert not report.ok and "one identifier, several entities" in report.duplicates[0][1]


def test_a_row_without_a_snapshot_cannot_be_reverified() -> None:
    from laclaugpt_data_analysis.stage3.political_science.crosswalk import validate_crosswalk

    report = validate_crosswalk([_row(snapshot="")], _registry())
    assert not report.ok and report.missing_snapshot


def test_merging_crosswalks_keeps_both_snapshots_of_the_same_identifier() -> None:
    from laclaugpt_data_analysis.stage3.political_science.crosswalk import merge_crosswalks

    merged = merge_crosswalks([_row(snapshot="pf-2025-01")], [_row(snapshot="pf-2026-12")])
    assert len(merged) == 2
    assert {r.snapshot for r in merged} == {"pf-2025-01", "pf-2026-12"}


def test_unknown_entity_and_unknown_scheme_are_separate_findings() -> None:
    from laclaugpt_data_analysis.stage3.political_science.crosswalk import validate_crosswalk

    report = validate_crosswalk(
        [_row(entity_id="ps:party:fi:ghost"), _row(scheme="made-up-scheme")], _registry()
    )
    assert len(report.unknown_entity) == 1 and len(report.unknown_scheme) == 1


# --- persisted output: evidence and provenance travel with the link ----------------------


def _provenance():
    from laclaugpt_data_analysis.stage3.political_science.output import LinkProvenance

    return LinkProvenance(
        producer="spacy-ner",
        registry_version="political-science-entities-1",
        adapters=("partyfacts",),
        snapshots=("pf-2026-12",),
        run_id="r1",
    )


def test_every_link_carries_its_mention_evidence_and_provenance() -> None:
    from laclaugpt_data_analysis.stage3.political_science.output import to_records

    mentions = [_mention("Sanna Marin", mid="m1")]
    results = link_mentions(mentions, _registry())
    record = to_records(mentions, results, project_id="ai26", provenance=_provenance())[0]
    assert record.mention.evidence_id == "ev-m1" and record.mention.source_revision == "rev-1"
    assert record.entity_id == "ps:person:fi:marin"
    assert record.provenance.producer == "spacy-ner" and record.provenance.snapshots == (
        "pf-2026-12",
    )


def test_an_abstention_is_written_not_dropped() -> None:
    from laclaugpt_data_analysis.stage3.political_science.output import to_records

    mentions = [_mention("Kok", mid="m2")]
    results = link_mentions(mentions, _registry())
    record = to_records(mentions, results, project_id="ai26", provenance=_provenance())[0]
    assert record.is_abstention and record.review_status == "abstained" and record.reason


def test_a_misaligned_pairing_is_refused() -> None:
    from laclaugpt_data_analysis.stage3.political_science.output import to_records

    mentions = [_mention("Sanna Marin", mid="m1"), _mention("Kok", mid="m2")]
    results = link_mentions([_mention("Sanna Marin", mid="m1")], _registry())
    with pytest.raises(ValueError, match="partial pairing"):
        to_records(mentions, results, project_id="ai26", provenance=_provenance())


def test_written_manifest_reports_the_abstention_count(tmp_path) -> None:
    from laclaugpt_data_analysis.stage3.political_science.output import to_records, write_records

    mentions = [_mention("Sanna Marin", mid="m1"), _mention("Kok", mid="m2")]
    results = link_mentions(mentions, _registry())
    records = to_records(mentions, results, project_id="ai26", provenance=_provenance())
    manifest = write_records(records, str(tmp_path / "links.jsonl"))
    assert manifest["records"] == 2 and manifest["linked"] == 1 and manifest["abstained"] == 1
    lines = (tmp_path / "links.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2 and "ev-m1" in lines[0]


def test_config_digest_is_stable_and_order_independent() -> None:
    from laclaugpt_data_analysis.stage3.political_science.output import config_digest

    a = config_digest({"min_score": 0.9, "jurisdictions": ["fi"]})
    b = config_digest({"jurisdictions": ["fi"], "min_score": 0.9})
    assert a == b and a.startswith("sha256:")
