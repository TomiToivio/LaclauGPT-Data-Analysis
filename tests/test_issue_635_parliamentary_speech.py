"""Synthetic Eduskunta handoff/DA/DNA integration; no real corpus data."""

from laclaugpt_data_analysis.ai26_dna_graph_input import convert_coded_record
from laclaugpt_data_analysis.ai26_graph_publish import statements_from_results
from laclaugpt_data_analysis.canonical_pipeline import PipelineContext, run_canonical_pipeline
from laclaugpt_data_analysis.context_envelope import build_prompt_envelope
from laclaugpt_data_analysis.dna_statement_coding import (
    DNAConceptCandidate,
    DNAEntityCandidate,
    DNAStatementBatch,
    DNAStatementCandidate,
)
from laclaugpt_data_analysis.interchange import from_collection_record
from laclaugpt_data_analysis.stages.evidence_gate import source_evidence
from test_dna_statement_coding import SequencedProvider, discourse, summary

TEXT = "Tekoälyn tutkimusta pitää rahoittaa."
TRANSLATION = "AI research should be funded."
URL = "urn:fi:eduskunta:speech:synthetic"


def handoff(*, translated=True, original=TEXT, upper=False):
    return from_collection_record(
        {
            "source_url": URL,
            "schema_version": "1.2.0",
            "source_native_ids": {"document_id": "PUH synthetic", "person_id": "123"},
            "source": {
                "source_type": "PARLIAMENTARY_SPEECH" if upper else "parliamentary_speech",
                "platform": "eduskunta",
                "author": "Aino Example",
                "language": "fi",
                "created_at": "2026-10-21T11:16:12+00:00",
                "raw_metadata": {
                    "speaker_id": "FI-Eduskunta:123",
                    "party_candidate": "Example party",
                    "parliamentary_group": "Example group",
                    "chair_utterance": "CHAIR ONLY",
                    "keyword_matched_context": [{"text": "NEIGHBOUR ONLY"}],
                    "matter": {"fi": {"eduskuntatunnus": "VNS synthetic"}},
                },
            },
            "content": {
                "text": original,
                "translated_text": TRANSLATION if translated else None,
                "language": "fi",
            },
            "raw_capture": {"payload": {"puheenvuoro": original, "chair": "RAW CHAIR ONLY"}},
            "collection_id": "ai26",
            "arena": "parliamentary",
        }
    )


def candidate(quote=TEXT, attribution="own", person="Aino Example", organization=None):
    return DNAStatementCandidate(
        person=DNAEntityCandidate(id="invented-model-id", label=person),
        organization=DNAEntityCandidate(label=organization) if organization else None,
        concept=DNAConceptCandidate(id="concept:funding", label="Research funding"),
        agreement=True,
        agreement_status="coded",
        evidence_text=quote,
        attribution=attribution,
    )


def run(record, candidates):
    provider = SequencedProvider([summary(), discourse(), DNAStatementBatch(statements=candidates)])
    result = run_canonical_pipeline(
        record,
        provider=provider,
        model="test",
        project_profile="ai26",
        context=PipelineContext(
            project_config={
                "analysis_phase": 2,
                "analysis": {"dna_statement_coding": {"enabled": True}},
            }
        ),
    )
    return result.model_dump(mode="json")


def test_handoff_separates_original_translation_and_context():
    record = handoff(upper=True)
    envelope = build_prompt_envelope(record, task="Test")
    assert TEXT in envelope.current_source.text and TRANSLATION in envelope.current_source.text
    assert "CHAIR ONLY" not in envelope.current_source.text
    assert "NEIGHBOUR ONLY" not in envelope.current_source.text
    assert "CHAIR ONLY" in envelope.source.text
    assert "parliamentary.evidence:v1" in envelope.task.provenance[0]
    assert not source_evidence(handoff(original=""))["available"]


def test_dna_coding_exports_only_original_own_speech_and_deduplicates():
    result = run(
        handoff(),
        [
            candidate(),
            candidate(),
            candidate(TRANSLATION),
            candidate("CHAIR ONLY"),
            candidate(attribution="reported"),
            candidate(person="Other speaker"),
            candidate(organization="Example party"),
        ],
    )
    statements = result["analysis"]["plugin_results"]["dna_statement_coding"]["proposal"][
        "statements"
    ]
    signed = [s for s in statements if not s["abstained"]]
    assert len(signed) == 1
    statement = signed[0]
    assert statement["actor_id"] == "FI-Eduskunta:123"
    assert statement["source_record_id"] == URL
    assert statement["evidence"]["start_char"] == 0
    assert statement["evidence"]["end_char"] == len(TEXT)
    assert statement["language"] == "fi"
    assert all(s["agreement"] is None for s in statements if s["abstained"])
    identities = {
        "actors": {"FI-Eduskunta:123": "actor:123"},
        "concepts": {"concept:funding": "concept:funding"},
    }
    assert len(convert_coded_record(result, identities)) == 1
    first = run(handoff(translated=False), [candidate()])
    assert (
        first["analysis"]["plugin_results"]["dna_statement_coding"]["proposal"]["statements"][0][
            "statement_id"
        ]
        == statement["statement_id"]
    )
    assert len(statements_from_results([first, result]).statements) == 1
    # A revised result abstaining must not leave the older signed result in the graph.
    revised = run(handoff(), [candidate(attribution="unknown")])
    assert not statements_from_results([result, revised]).statements
