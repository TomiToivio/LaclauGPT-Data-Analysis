"""Pin the codebook-context preparation independently of model calls."""

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.codebooks import CodebookEntry, entries_fingerprint
from laclaugpt_data_analysis.stages import runner
from laclaugpt_data_analysis.stages.run_context import PipelineContext
from laclaugpt_data_analysis.stages.run_provenance import (
    codebook_context_audit,
    codebook_revision_source,
    prepare_codebook_context,
)


def test_implicit_revision_uses_entries_without_mutating_caller() -> None:
    caller = PipelineContext()
    record = CanonicalRecord(source_url="https://example.invalid/fixture")
    entries = [CodebookEntry(kind="signifier", label="synthetic label")]
    effective = prepare_codebook_context(record, caller, entries)
    audit = record.intermediate.stage_outputs["phase1_codebook_context"][-1]
    assert caller.codebook_revision == ""
    assert caller.codebook_provenance == {}
    assert effective.codebook_revision == entries_fingerprint(entries)
    assert audit["codebook_revision_source"] == "entries_content_fingerprint"
    assert audit["evidence_role"] == "researcher_context"
    assert audit["selected_entries"] == []
    assert record.analysis.codebook_refs == []
    assert record.evidence == []


def test_caller_supplied_revision_is_not_rewritten() -> None:
    caller = PipelineContext(
        codebook_revision="supplied", codebook_provenance={"source": "fixture"}
    )
    before = caller.model_dump(mode="json")
    entries = [CodebookEntry(kind="signifier", label="synthetic")]
    record = CanonicalRecord(source_url="https://example.invalid/fixture")
    effective = prepare_codebook_context(record, caller, entries)
    audit = record.intermediate.stage_outputs["phase1_codebook_context"][-1]
    assert effective is caller
    assert caller.model_dump(mode="json") == before
    assert audit["codebook_revision_source"] == "supplied_by_caller"
    assert audit["entries_sha256"] == entries_fingerprint(entries)
    assert audit["codebook"] == {"source": "fixture"}


def test_frozen_revision_and_empty_entry_audit_are_distinct() -> None:
    caller = PipelineContext(
        codebook_revision="frozen-fixture",
        codebook_provenance={"frozen_file_sha256": "frozen-fixture"},
    )
    record = CanonicalRecord(source_url="https://example.invalid/fixture")
    effective = prepare_codebook_context(record, caller, [])
    audit = record.intermediate.stage_outputs["phase1_codebook_context"][-1]
    assert effective is caller
    assert audit["codebook_revision_source"] == "run_manifest_file_sha256"
    assert audit["enabled"] is False
    assert audit["entry_count"] == 0
    assert audit["entries_sha256"] == entries_fingerprint([])


def test_empty_context_records_each_attempt_and_preserves_compatibility() -> None:
    caller = PipelineContext()
    record = CanonicalRecord(source_url="https://example.invalid/fixture")
    for _ in range(2):
        assert prepare_codebook_context(record, caller, []) is caller
    history = record.intermediate.stage_outputs["phase1_codebook_context"]
    assert len(history) == 2
    assert all(item["codebook_revision_source"] == "none" for item in history)
    assert all(item["codebook_revision"] == "" for item in history)
    assert runner.entries_fingerprint is entries_fingerprint
    assert runner.codebook_context_audit is codebook_context_audit
    assert runner.codebook_revision_source is codebook_revision_source
