"""The analysis runner honours the codebook arena scope (#222, #228). Synthetic records only."""

from __future__ import annotations

import textwrap

from laclaugpt.codebook_canonical import load_codebook
from laclaugpt.pipeline_models import HumanPipelineRecord
from laclaugpt.pipeline_runner import _split_by_scope

SAMPLE = """
codebook_id: ai26
format_version: "1"
version: "2026-12-08"
title: Synthetic
project: ai26
scope:
  arenas: [parliamentary]
  pause_other_arenas: true
entries: []
"""


def _book(tmp_path):
    path = tmp_path / "codebook.yaml"
    path.write_text(textwrap.dedent(SAMPLE), encoding="utf-8")
    return load_codebook(path)


def _record(url: str, **metadata):
    return HumanPipelineRecord(source_url=url, project="ai26", metadata=metadata)


def test_only_in_scope_records_reach_the_steps(tmp_path):
    records = [
        _record("https://example.invalid/mp", arena="parliamentary"),
        _record("https://example.invalid/lab", arena="elites"),
        _record("https://example.invalid/raw", raw_metadata={"arena": "grassroots"}),
        _record("https://example.invalid/unlabelled"),
    ]
    active, paused = _split_by_scope(records, _book(tmp_path))
    assert [r.source_url for r in active] == ["https://example.invalid/mp"]
    assert len(paused) == 3


def test_scope_off_keeps_every_record(tmp_path):
    path = tmp_path / "codebook_off.yaml"
    path.write_text(
        textwrap.dedent(SAMPLE).replace("pause_other_arenas: true", "pause_other_arenas: false"),
        encoding="utf-8",
    )
    records = [_record("https://example.invalid/a", arena="elites")]
    active, paused = _split_by_scope(records, load_codebook(path))
    assert len(active) == 1 and paused == []
