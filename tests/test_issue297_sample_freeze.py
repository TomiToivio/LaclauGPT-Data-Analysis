"""Freezing the pilot sample (#297): the bounds and refusals that make the comparison meaningful.

A sample that can be enlarged or edited between views makes the comparison meaningless, so the freezer
refuses rather than warns. These tests use invented passages.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from laclaugpt_data_analysis.stage3.signifier_dossier import (
    SampleError,
    freeze_sample,
    load_sample,
    write_sample,
)


def rows(count: int, **overrides):
    return [
        {
            "passage_id": f"p{i:02d}",
            "text": f"Puheenvuoro {i}: tekoäly on työkalu.",
            "speaker": "MP A",
            "published": "2026-12-01",
            "url": f"https://example.invalid/{i}",
            **overrides,
        }
        for i in range(count)
    ]


def test_thirty_passages_are_frozen_with_a_digest():
    sample = freeze_sample(rows(30), sample_id="pilot-1")
    assert len(sample.passages) == 30
    assert len(sample.sha256) == 64


def test_a_sample_below_the_bound_is_refused_rather_than_accepted_quietly():
    with pytest.raises(SampleError, match="below the frozen minimum"):
        freeze_sample(rows(29), sample_id="pilot-1")


def test_a_sample_above_the_bound_is_refused_too():
    with pytest.raises(SampleError, match="exceeds the frozen maximum"):
        freeze_sample(rows(51), sample_id="pilot-1")


def test_a_duplicate_passage_id_is_refused():
    data = rows(30)
    data[5]["passage_id"] = data[4]["passage_id"]
    with pytest.raises(SampleError, match="duplicate passage_id"):
        freeze_sample(data, sample_id="pilot-1")


def test_an_unattributed_passage_is_refused():
    with pytest.raises(SampleError, match="speaker"):
        freeze_sample(rows(30, speaker="  "), sample_id="pilot-1")


def test_a_passage_without_a_url_is_refused_because_a_reader_cannot_check_it():
    with pytest.raises(SampleError, match="url is required"):
        freeze_sample(rows(30, url=""), sample_id="pilot-1")


def test_the_url_requirement_can_be_lifted_explicitly():
    sample = freeze_sample(rows(30, url=""), sample_id="pilot-1", require_url=False)
    assert len(sample.passages) == 30


def test_an_empty_sample_id_is_refused():
    with pytest.raises(SampleError, match="sample_id is required"):
        freeze_sample(rows(30), sample_id="   ")


def test_the_same_rows_freeze_to_the_same_digest():
    a = freeze_sample(rows(30), sample_id="pilot-1")
    b = freeze_sample(rows(30), sample_id="pilot-1")
    assert a.sha256 == b.sha256, "the digest must depend on content, not on time"


def test_write_and_load_round_trip(tmp_path: Path):
    sample = freeze_sample(rows(30), sample_id="pilot-1")
    path = write_sample(sample, tmp_path / "sample.json")
    loaded = load_sample(path)
    assert loaded.sha256 == sample.sha256
    assert [p.passage_id for p in loaded.passages] == [p.passage_id for p in sample.passages]


def test_editing_the_file_after_freezing_is_detected(tmp_path: Path):
    """The whole point: an annotation recorded against this sample must not silently meet different data."""
    sample = freeze_sample(rows(30), sample_id="pilot-1")
    path = write_sample(sample, tmp_path / "sample.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["passages"][0]["text"] = "muokattu teksti"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(SampleError, match="digest mismatch"):
        load_sample(path)
