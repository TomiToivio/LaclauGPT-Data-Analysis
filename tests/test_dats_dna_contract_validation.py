"""DATS/DNA contract validation tests (roadmap backlog item 3).

The validator must map every field of a DATS-style annotation and a DNA
statement onto canonical record fields, classify each mapping as NATIVE or
PROJECTED, and refuse to let any field be lost silently. A LOST field is an
explicit failure, not a footnote.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
DATTS = FIXTURES / "dats_annotation_v1.json"
DNA = FIXTURES / "dna_statement_v1.csv"

SPEC = importlib.util.spec_from_file_location(
    "validate_dats_dna_contract", ROOT / "scripts" / "validate_dats_dna_contract.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def test_dats_annotation_fixture_is_a_json_object():
    payload = MODULE.load_dats_annotation(DATTS)
    assert payload["source_url"] == "https://example.org/synthetic/record/1"
    assert payload["code_name"] == "tekoaly"


def test_dna_statement_fixture_is_a_single_row():
    row = MODULE.load_dna_statement(DNA)
    assert row["statement_id"] == "s1"
    assert row["source_url"] == "https://example.org/synthetic/record/1"


def test_validate_returns_counts_and_no_field_loss():
    report = MODULE.validate(DATTS, DNA)
    assert report["counts"]["lost"] == 0
    assert report["counts"]["native"] > 0
    assert report["counts"]["projected"] > 0
    assert report["counts"]["total"] == report["counts"]["native"] + report["counts"]["projected"]
    assert report["field_loss"] == []


def test_every_input_field_is_classified_native_or_projected():
    report = MODULE.validate(DATTS, DNA)
    dats_fields = MODULE.load_dats_annotation(DATTS)
    for field in dats_fields:
        entries = [e for e in report["sources"]["dats_annotation"]["fields"] if e["field"] == field]
        assert entries, f"DATS field {field!r} is missing from the report"
        assert entries[0]["kind"] in ("NATIVE", "PROJECTED")
    dna_fields = MODULE.load_dna_statement(DNA)
    for field in dna_fields:
        entries = [e for e in report["sources"]["dna_statement"]["fields"] if e["field"] == field]
        assert entries, f"DNA field {field!r} is missing from the report"
        assert entries[0]["kind"] in ("NATIVE", "PROJECTED")


def test_native_fields_land_on_canonical_fields():
    report = MODULE.validate(DATTS, DNA)
    canonical = report["canonical_record"]
    assert canonical["schema_version"] == MODULE.CONTRACT_SCHEMA_VERSION
    assert canonical["source_url"] == "https://example.org/synthetic/record/1"
    # NATIVE source_url mapping: identity survives into the canonical record.
    assert canonical["source_url"] == "https://example.org/synthetic/record/1"
    # NATIVE applied_at / timestamp land on provenance and source timestamps.
    assert canonical["provenance"][0]["created_at"] == "2026-09-17T09:00:00+00:00"
    assert canonical["source"]["created_at"] == "2026-09-17T09:00:00+00:00"


def test_projected_fields_are_carried_into_the_record():
    report = MODULE.validate(DATTS, DNA)
    canonical = report["canonical_record"]
    # DATS code becomes the analysis object's label; DNA concept label too.
    analysis_object = canonical["analysis"]["analysis_objects"][0]
    assert analysis_object["label"] == "tekoaly"
    assert analysis_object["object_type"] == "observation"
    assert analysis_object["epistemic_type"] == "SOURCE_OBSERVATION"
    # Source unit text and character offsets from the annotation.
    assert canonical["source_units"][0]["text"] == "Tekoäly muuttaa yhteiskuntaa."
    assert canonical["source_units"][0]["text_start"] == 0
    assert canonical["source_units"][0]["text_end"] == 7
    # Native platform ids preserved.
    assert canonical["source_native_ids"]["dats_annotation_id"] == "dats-ann-0001"
    assert canonical["source_native_ids"]["dna_statement_id"] == "s1"
    # DNA evidence is grounded in the canonical evidence list.
    assert canonical["evidence"][0]["evidence_id"] == "ev-1"


def test_json_report_written_with_distinct_kinds():
    report = MODULE.validate(DATTS, DNA)
    json_path, md_path = MODULE.write_reports(report, "/tmp/dats-dna-report-test")
    try:
        on_disk = json.loads(json_path.read_text())
        assert on_disk["counts"] == report["counts"]
        kinds = {e["kind"] for section in on_disk["sources"].values() for e in section["fields"]}
        assert kinds == {"NATIVE", "PROJECTED"}
    finally:
        json_path.unlink(missing_ok=True)
        md_path.unlink(missing_ok=True)


def test_markdown_summary_distinguishes_native_and_projected():
    report = MODULE.validate(DATTS, DNA)
    markdown = MODULE.markdown_summary(report)
    assert "NATIVE" in markdown and "PROJECTED" in markdown
    assert "LOST" in markdown
    assert MODULE.CANONICAL_CONTRACT_URL in markdown
    # The guarantee sentence is explicit about silent drops.
    assert "silently dropped" in markdown


def test_unmapped_field_is_reported_as_lost():
    """A field outside the mapping table must surface as LOST, never vanish."""
    inputs = dict(MODULE.load_dats_annotation(DATTS))
    inputs["mystery_native_field"] = "synthetic-surprise"
    record = MODULE._canonical_skeleton(inputs["source_url"])
    report = MODULE.build_mapping(inputs, MODULE.DATS_ANNOTATION_MAP, record, object_index=0)
    lost = [entry for entry in report if entry["kind"] == "LOST"]
    assert [entry["field"] for entry in lost] == ["mystery_native_field"]
    assert "mystery_native_field" not in record  # not silently fabricated


def test_validate_fails_when_source_urls_diverge(tmp_path):
    dats = tmp_path / "diverged.json"
    payload = dict(MODULE.load_dats_annotation(DATTS))
    payload["source_url"] = "https://other.example.org/record/9"
    dats.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="must reference the same source_url"):
        MODULE.validate(dats, DNA)


def test_main_exits_zero_on_clean_fixtures(tmp_path, capsys):
    out = tmp_path / "report"
    code = MODULE.main(["--dats", str(DATTS), "--dna", str(DNA), "--output-dir", str(out)])
    assert code == 0
    assert "0 LOST" in capsys.readouterr().out
    assert (out / "field_loss_report.json").is_file()
    assert (out / "field_loss_report.md").is_file()


def test_main_exits_two_when_a_field_is_lost(tmp_path, capsys):
    dats = tmp_path / "tampered.json"
    payload = dict(MODULE.load_dats_annotation(DATTS))
    payload["brand_new_unmapped_field"] = "boom"
    dats.write_text(json.dumps(payload))
    code = MODULE.main(
        ["--dats", str(dats), "--dna", str(DNA), "--output-dir", str(tmp_path / "out")]
    )
    assert code == 2
    out = capsys.readouterr().out
    assert "1 LOST" in out or "LOST" in out


def test_flat_csv_values_are_coerced_to_types():
    assert MODULE._coerce("0.9") == 0.9
    assert MODULE._coerce("7") == 7
    assert MODULE._coerce('{"country": "FI"}') == {"country": "FI"}
    assert MODULE._coerce("true") is True
    assert MODULE._coerce("plain") == "plain"
