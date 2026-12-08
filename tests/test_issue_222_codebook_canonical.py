"""Test the shared-codebook reader (#222). Synthetic codebook only."""

from __future__ import annotations

import textwrap

import pytest
from laclaugpt.codebook_canonical import (
    describe_annotation,
    filter_records_by_scope,
    load_codebook,
)


def _write(tmp_path, body: str):
    path = tmp_path / "codebook.yaml"
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


SAMPLE = """
codebook_id: ai26
format_version: "1"
version: "2026-12-08"
title: Synthetic
project: ai26
scope:
  arenas: [parliamentary]
  pause_other_arenas: true
entries:
  - kind: sign
    id: artificial_intelligence
    english:
      signified: Artificial intelligence
      definition: "Synthetic definition."
      wikipedia: https://en.wikipedia.org/wiki/Artificial_intelligence
    finnish:
      signified: Tekoäly
      definition: "Synteettinen määritelmä."
      wikipedia: https://fi.wikipedia.org/wiki/Teko%C3%A4ly
"""


def test_loads_ids_labels_and_definitions_in_both_languages(tmp_path):
    book = load_codebook(_write(tmp_path, SAMPLE))
    assert book.codebook_id == "ai26"
    assert book.version == "2026-12-08"
    assert book.label("artificial_intelligence") == "Artificial intelligence"
    assert book.label("artificial_intelligence", "finnish") == "Tekoäly"
    assert book.definition("artificial_intelligence", "finnish").startswith("Synteettinen")


def test_scope_decides_arena_activity(tmp_path):
    book = load_codebook(_write(tmp_path, SAMPLE))
    assert book.arenas == ("parliamentary",)
    assert book.arena_active("parliamentary") is True
    assert book.arena_active("elites") is False
    assert book.arena_active(None) is False


def test_refuses_a_duplicate_id(tmp_path):
    body = SAMPLE.replace(
        "  - kind: sign\n    id: artificial_intelligence",
        "  - kind: sign\n    id: artificial_intelligence\n  - kind: sign\n    id: artificial_intelligence",
    )
    with pytest.raises(ValueError):
        load_codebook(_write(tmp_path, body))


def test_refuses_an_unknown_format(tmp_path):
    body = SAMPLE.replace('format_version: "1"', 'format_version: "2"')
    with pytest.raises(ValueError):
        load_codebook(_write(tmp_path, body))


def _book(tmp_path):
    return load_codebook(_write(tmp_path, SAMPLE))


def test_backlog_split_follows_the_same_scope_rule(tmp_path):
    book = _book(tmp_path)
    backlog = [
        {"source_url": "https://example.invalid/1", "arena": "parliamentary"},
        {
            "source_url": "https://example.invalid/2",
            "source": {"raw_metadata": {"arena": "elites"}},
        },
        {"source_url": "https://example.invalid/3"},  # unlabelled
    ]
    active, paused = filter_records_by_scope(backlog, book)
    assert [r["source_url"] for r in active] == ["https://example.invalid/1"]
    assert len(paused) == 2


def test_annotation_resolves_to_label_and_codebook_version(tmp_path):
    book = _book(tmp_path)
    described = describe_annotation(
        {"entry_id": "artificial_intelligence", "source_url": "https://example.invalid/1"},
        book,
        lang="finnish",
    )
    assert described["label"] == "Tekoäly"
    assert described["codebook_id"] == "ai26"
    assert described["codebook_version"] == "2026-12-08"
    assert described["source_url"].endswith("/1")


def test_annotation_with_unknown_id_keeps_the_id_visible(tmp_path):
    described = describe_annotation({"entry_id": "not_defined"}, _book(tmp_path))
    assert described["label"] == "not_defined"
    assert described["definition"] == ""
