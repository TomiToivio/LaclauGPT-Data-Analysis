"""Pin observable behavior of the original pipeline and research writers."""

import csv
import json
from pathlib import Path

import pytest
from tools.trace_record import analyze_example, main

from laclaugpt_data_analysis.exporters import (
    write_multimodal_csv,
    write_multimodal_jsonl,
    write_research_bundle,
)
from laclaugpt_data_analysis.multimodal.evidence import MultimodalEvidenceBundle


def test_example_matches_readme(capsys: pytest.CaptureFixture[str]) -> None:
    """Check that the documented evidence link can be reproduced offline."""
    main()
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert f"```text\n{capsys.readouterr().out}```" in readme


def test_supported_demand_keeps_its_evidence() -> None:
    """The candidate must still point to the source via the same evidence ID."""
    record = analyze_example()
    assert record.analysis.summary == "Residents ask for a vote."
    (demand,) = record.analysis.demands
    assert demand.label == "public vote"
    assert demand.evidence_ids == ["demand:1:evidence:1"]
    graph = record.intermediate.stage_outputs["discourse_graph"][-1]
    (edge,) = graph["edges"]
    assert edge["source"] == demand.evidence_ids[0]
    assert edge["type"] == "EVIDENCE_IN"
    assert edge["target"] == record.source_url


@pytest.mark.parametrize("text", ["", "  "])
def test_missing_source_preserves_abstention(text: str) -> None:
    """Missing text cannot become a demand just because a reply is available."""
    record = analyze_example(text)
    assert record.analysis.status == "no_evidence"
    assert record.analysis.summary is None
    assert not record.analysis.demands
    assert "discourse_graph" not in record.intermediate.stage_outputs


def test_empty_bundle_keeps_headers(tmp_path: Path) -> None:
    """An empty sample must stay distinguishable from a failed export."""
    paths = write_research_bundle([], tmp_path)
    assert paths["reports"] == []
    assert (tmp_path / "analysis.jsonl").read_bytes() == b""
    with (tmp_path / "analysis_researchers.csv").open(encoding="utf-8") as handle:
        (header,) = csv.reader(handle)
    assert header[:2] == ["schema_version", "source_url"]


def test_missing_media_in_both_formats(tmp_path: Path) -> None:
    """A missing source URI is null in JSON and an empty cell in CSV."""
    records = [
        MultimodalEvidenceBundle(document_id="b"),
        MultimodalEvidenceBundle(document_id="a", missing_modalities=["video", "audio", "video"]),
    ]
    write_multimodal_jsonl(records, tmp_path / "media.jsonl")
    write_multimodal_csv(records, tmp_path / "media.csv")
    rows = [
        json.loads(line)
        for line in (tmp_path / "media.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [row["document_id"] for row in rows] == ["a", "b"]
    assert rows[0]["source_uri"] is None
    assert rows[0]["missing_modalities"] == ["video", "audio", "video"]
    with (tmp_path / "media.csv").open(encoding="utf-8") as handle:
        first, second = csv.DictReader(handle)
    assert first["source_uri"] == ""
    assert first["missing_modalities"] == "audio,video"
    assert second["document_id"] == "b"
