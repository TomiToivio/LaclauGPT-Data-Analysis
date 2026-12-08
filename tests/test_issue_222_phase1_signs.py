"""Shared codebook signs, read for Phase 1 (#222). Synthetic fixtures only."""

from __future__ import annotations

import textwrap

import pytest

from laclaugpt_data_analysis.shared_codebook import (
    SharedCodebookError,
    load_shared_codebook,
    phase1_entries,
    scan_signifiers,
)

CODEBOOK = """
codebook_id: ai26
format_version: "1"
version: "2026-12-08"
title: Synthetic AI26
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
      signifiers:
        symbols: ["artificial intelligence", "super intelligence"]
    finnish:
      signified: Tekoäly
      definition: "Synteettinen määritelmä."
      signifiers:
        symbols: ["tekoäly"]
  - kind: formation
    id: not_a_sign
    english: {label: Formation, definition: "Ignored here."}
"""


def _book(tmp_path):
    path = tmp_path / "ai26.yaml"
    path.write_text(textwrap.dedent(CODEBOOK), encoding="utf-8")
    return load_shared_codebook(path)


def test_only_signs_are_loaded_and_both_languages_are_kept(tmp_path):
    book = _book(tmp_path)
    assert book.codebook_id == "ai26"
    assert book.version == "2026-12-08"
    assert [entry.id for entry in book.entries] == ["artificial_intelligence"]
    entry = book.entries[0]
    assert entry.label("en") == "Artificial intelligence"
    assert entry.label("fi") == "Tekoäly"
    assert ("tekoäly", "symbol") in entry.forms()


def test_longest_signifier_wins_and_spans_are_recorded(tmp_path):
    book = _book(tmp_path)
    text = "A super intelligence is not an artificial intelligence."
    matches = scan_signifiers(text, book)
    assert [m.matched_form for m in matches] == ["super intelligence", "artificial intelligence"]
    first = matches[0]
    assert text[first.start : first.end] == "super intelligence"
    assert first.entry_id == "artificial_intelligence"
    assert first.codebook_version == "2026-12-08"


def test_matching_is_case_insensitive_whole_word_and_non_overlapping(tmp_path):
    book = _book(tmp_path)
    text = "Tekoäly, TEKOÄLY ja tekoälytön."
    matches = scan_signifiers(text, book)
    assert [m.matched_form for m in matches] == ["Tekoäly", "TEKOÄLY"]
    assert all(text[m.start : m.end].lower() == "tekoäly" for m in matches)


def test_annotation_carries_source_label_and_version(tmp_path):
    book = _book(tmp_path)
    match = scan_signifiers("Tekoäly muuttaa työtä.", book)[0]
    annotation = match.as_annotation(book, "https://example.invalid/1", language="fi")
    assert annotation["entry_id"] == "artificial_intelligence"
    assert annotation["label"] == "Tekoäly"
    assert annotation["location"] == {"kind": "char_span", "start": 0, "end": 7}
    assert annotation["source_url"] == "https://example.invalid/1"
    assert annotation["display"] == "Tekoäly (ai26 2026-12-08)"


def test_phase1_entries_preserve_the_shared_id(tmp_path):
    rows = phase1_entries(_book(tmp_path), language="fi")
    assert rows[0]["id"] == "sign.artificial_intelligence"
    assert rows[0]["label"] == "Tekoäly"
    assert "tekoäly" in rows[0]["aliases"]
    assert rows[0]["metadata"]["shared_entry_id"] == "artificial_intelligence"
    assert rows[0]["metadata"]["codebook_version"] == "2026-12-08"


def test_arena_scope_is_the_shared_rule(tmp_path):
    book = _book(tmp_path)
    assert book.arena_active("parliamentary") is True
    assert book.arena_active("elites") is False
    assert book.arena_active(None) is False


def test_unknown_format_version_is_refused(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(
        "codebook_id: x\nformat_version: '2'\nversion: '1'\nentries: []\n", encoding="utf-8"
    )
    with pytest.raises(SharedCodebookError):
        load_shared_codebook(path)
