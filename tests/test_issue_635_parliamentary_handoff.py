"""The Eduskunta handoff, validated against both vocabularies (#635).

Collection landed `eduskunta.to_record` (#562); #635 describes the same contract with different names
(`parliamentary_speech`, `source_native_ids.speech_id/person_id`, `party_candidate`, `chair_utterance`)
while the collector emits `speech`, nests the ids in `raw_metadata`, and keeps the chair's turn inside
`raw_metadata.chair`. No parliamentary record exists in the store yet, so this is the moment to decide what
Analysis reads — not after a backfill silently ingests nothing.

These tests use synthetic records in **both** shapes, because a fixture that only matches the shipped code
would pass while the contract stayed broken.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.parliamentary import (
    ParliamentaryRecordError,
    distinct_speeches,
    is_parliamentary_speech,
    quote,
    relation_candidates,
    speech_view,
)

FINNISH = "Arvoisa puhemies! Tekoäly on työväline, ei itsetarkoitus. Hallituksen esitys jättää kansalaiset sivuun."


def collector_shaped(**overrides):
    """Exactly what `eduskunta.to_record` writes today."""
    record = {
        "schema_version": "1.2.0",
        "project_id": "ai26",
        "source_url": "eduskunta:PUH 99/2025/5/1/3",
        "source": {
            "platform": "eduskunta",
            "source_type": "speech",
            "author": "Kaisa Garedew",
            "author_id": "1234",
            "created_at": "2026-10-13T12:18:38+00:00",
            "language": "fi",
            "country": "FI",
            "arena": "parliamentary",
            "raw_metadata": {
                "speech_id": "PUH 99/2025/5/1/3",
                "speaker_person_id": "1234",
                "speaker_name": "Kaisa Garedew",
                "speaker_role": "Member of Parliament",
                "party": "Vasemmistoliitto",
                "group_name": "Vasemmistoliiton eduskuntaryhmä",
                "matter": {
                    "id": "HE 12/2026",
                    "title": "Hallituksen esitys tekoälylaiksi",
                    "type": "HE",
                },
                "agenda": {"item": "5", "title": "Tekoälylaki"},
                "chair": {"person_id": "9", "name": "Puhemies", "text": "Seuraava puheenvuoro."},
                "translation": {"state": "pending", "target": "en"},
            },
        },
        "content": {"text": FINNISH, "language": "fi"},
        "analysis": {},
    }
    record.update(overrides)
    return record


def contract_shaped(**overrides):
    """The same speech written the way #635 words it."""
    record = collector_shaped()
    record["source_native_ids"] = {"speech_id": "PUH 99/2025/5/1/3", "person_id": "1234"}
    record["source"]["source_type"] = "parliamentary_speech"
    record["source"]["raw_metadata"] = {
        "speaker_id": "1234",
        "speaker_role": "Member of Parliament",
        "party_candidate": "Vasemmistoliitto",
        "parliamentary_group": "Vasemmistoliiton eduskuntaryhmä",
        "matter": {"id": "HE 12/2026", "title": "Hallituksen esitys tekoälylaiksi", "type": "HE"},
        "agenda": {"item": "5", "title": "Tekoälylaki"},
        "chair_utterance": "Seuraava puheenvuoro.",
        "keyword_matched_context": "tekoäly (1 osuma)",
    }
    record["content"]["translated_text"] = (
        "Madam Speaker! Artificial intelligence is a tool, not an end."
    )
    record.update(overrides)
    return record


class TestBothVocabulariesAreOneContract:
    def test_a_collector_shaped_record_is_recognised(self) -> None:
        assert is_parliamentary_speech(collector_shaped()) is True

    def test_a_contract_shaped_record_is_recognised(self) -> None:
        assert is_parliamentary_speech(contract_shaped()) is True

    def test_a_press_release_is_not_a_speech(self) -> None:
        other = collector_shaped()
        other["source"]["platform"] = "web"
        other["source"]["source_type"] = "press_release"
        assert is_parliamentary_speech(other) is False

    def test_the_two_shapes_produce_the_same_citable_identity(self) -> None:
        """This is the regression the drift would have caused: one shape ingesting, one silently empty."""
        emitted, contract = speech_view(collector_shaped()), speech_view(contract_shaped())

        assert emitted.speech_id == contract.speech_id == "PUH 99/2025/5/1/3"
        assert emitted.person_id == contract.person_id == "1234"
        assert emitted.text == contract.text == FINNISH

    def test_the_identity_basis_says_which_field_it_came_from(self) -> None:
        assert speech_view(collector_shaped()).identity_basis == "metadata:raw_metadata"
        assert speech_view(contract_shaped()).identity_basis == "native:source_native_ids"

    def test_a_speech_number_in_the_uri_is_enough(self) -> None:
        record = collector_shaped()
        record["source"]["raw_metadata"].pop("speech_id")
        view = speech_view(record)

        assert view.speech_id == "PUH 99/2025/5/1/3"
        assert view.identity_basis == "uri:source_url"


class TestTheTextIsTheSpeakerS:
    def test_the_original_finnish_text_is_what_is_cited(self) -> None:
        view = speech_view(contract_shaped())

        assert view.text == FINNISH
        assert view.language == "fi"

    def test_a_translation_is_not_evidence(self) -> None:
        """Quoting the translation would be quoting this pipeline, not the Member of Parliament."""
        view = speech_view(contract_shaped())

        assert view.translated_text.startswith("Madam Speaker!")
        assert view.translation_is_evidence is False

    def test_the_chair_s_utterance_stays_out_of_the_speech_text(self) -> None:
        """Both shapes carry it; neither may fold it into what the speaker said."""
        for record in (collector_shaped(), contract_shaped()):
            view = speech_view(record)
            assert view.chair_text == "Seuraava puheenvuoro."
            assert view.chair_text not in view.text

    def test_a_span_quotes_the_finnish_words_at_the_offsets_given(self) -> None:
        view = speech_view(collector_shaped())
        start = view.text.index("Tekoäly on työväline")

        evidence = quote(view, start, start + len("Tekoäly on työväline"))

        assert evidence["quote"] == "Tekoäly on työväline"
        assert evidence["speech_id"] == "PUH 99/2025/5/1/3"
        assert evidence["start_char"] == start
        assert view.text[evidence["start_char"] : evidence["end_char"]] == evidence["quote"]

    def test_a_span_outside_the_text_is_refused(self) -> None:
        view = speech_view(collector_shaped())
        with pytest.raises(ParliamentaryRecordError):
            quote(view, -1, 4)
        with pytest.raises(ParliamentaryRecordError):
            quote(view, 0, len(view.text) + 10)


class TestAffiliationIsADescriptorNotAnIdentity:
    def test_party_is_recorded_and_marked_unverified(self) -> None:
        view = speech_view(contract_shaped())

        assert view.party_descriptor == "Vasemmistoliitto"
        assert view.party_is_verified is False

    def test_the_same_party_in_the_collector_shape_reads_the_same_way(self) -> None:
        assert speech_view(collector_shaped()).party_descriptor == "Vasemmistoliitto"


class TestNoEdgeIsInferredFromProcedure:
    def test_two_speeches_sharing_everything_procedural_produce_no_relation(self) -> None:
        """Same party, same group, same matter, same agenda, adjacent — and still not a conversation."""
        first = speech_view(collector_shaped())
        second_record = collector_shaped()
        second_record["source"]["raw_metadata"]["speech_id"] = "PUH 100/2025/5/1/4"
        second_record["source_url"] = "eduskunta:PUH 100/2025/5/1/4"
        second = speech_view(second_record)

        assert relation_candidates([first, second]) == []

    def test_a_single_speech_produces_no_self_edge(self) -> None:
        assert relation_candidates([speech_view(collector_shaped())]) == []


class TestRevisionsAndTranslationsAreOneSpeech:
    def test_a_revised_record_replaces_the_earlier_one(self) -> None:
        first = speech_view(collector_shaped())
        revised_record = collector_shaped()
        revised_record["source"]["created_at"] = "2026-10-14T09:00:00+00:00"
        revised_record["content"]["text"] = FINNISH + " (täydennetty)"
        revised = speech_view(revised_record)

        survivors = distinct_speeches([first, revised])

        assert len(survivors) == 1
        assert survivors[0].text.endswith("(täydennetty)")

    def test_a_translated_variant_is_the_same_speech_not_a_second_one(self) -> None:
        finnish = speech_view(collector_shaped())
        translated_record = collector_shaped()
        translated_record["content"]["translated_text"] = "Madam Speaker! AI is a tool."
        translated = speech_view(translated_record)

        assert len(distinct_speeches([finnish, translated])) == 1

    def test_two_different_speeches_stay_two(self) -> None:
        other_record = collector_shaped()
        other_record["source"]["raw_metadata"]["speech_id"] = "PUH 101/2025/5/1/5"
        other_record["source_url"] = "eduskunta:PUH 101/2025/5/1/5"

        assert (
            len(distinct_speeches([speech_view(collector_shaped()), speech_view(other_record)]))
            == 2
        )


class TestTheDownstreamExportKeepsTheSpeech:
    """The issue asks for a review of downstream exports before Laskin activation."""

    def test_a_parliamentary_statement_exports_with_its_speech_uri_and_an_exact_anchor(
        self, tmp_path
    ):
        import sqlite3

        from laclaugpt_data_analysis.discourse_network.models import DiscourseStatement
        from laclaugpt_data_analysis.interoperability.dna.native import export_dna_project

        view = speech_view(collector_shaped())
        start = view.text.index("Tekoäly on työväline")
        span = quote(view, start, start + len("Tekoäly on työväline"))
        statement = DiscourseStatement(
            statement_id=f"stmt:{view.speech_id}:1",
            source_url=view.source_url,
            actor_id=view.person_id,
            actor_name=view.speaker_name,
            person_id=view.person_id,
            person_name=view.speaker_name,
            concept_id="concept:ai",
            concept_label="tekoäly",
            language=view.language,
            evidence={
                "quote": span["quote"],
                "start_char": span["start_char"],
                "end_char": span["end_char"],
                "exact": True,
            },
            collection_id="ai26",
        )
        out = tmp_path / "dna.sqlite"

        export_dna_project([statement], out, document_texts={view.source_url: view.text})

        con = sqlite3.connect(out)
        try:
            source, text = con.execute("SELECT Source, Text FROM DOCUMENTS").fetchone()
            anchor_start, anchor_stop = con.execute("SELECT Start, Stop FROM STATEMENTS").fetchone()
        finally:
            con.close()

        # An `eduskunta:` URI is not an http URL; the exporter must carry it as the document identity
        # rather than rejecting or rewriting it. Measured, not assumed.
        assert source == "eduskunta:PUH 99/2025/5/1/3"
        assert text == FINNISH
        assert text[anchor_start:anchor_stop] == "Tekoäly on työväline"


class TestRefusals:
    def test_a_speech_without_text_is_refused(self) -> None:
        record = collector_shaped()
        record["content"]["text"] = "   "
        with pytest.raises(ParliamentaryRecordError):
            speech_view(record)

    def test_a_speech_without_any_identity_is_refused(self) -> None:
        record = collector_shaped()
        record["source_url"] = "https://example.invalid/not-a-speech-number"
        record["source"]["raw_metadata"].pop("speech_id")
        with pytest.raises(ParliamentaryRecordError):
            speech_view(record)

    def test_a_non_speech_record_is_refused(self) -> None:
        with pytest.raises(ParliamentaryRecordError):
            speech_view({"source": {"platform": "x", "source_type": "post"}, "source_url": "x:1"})
