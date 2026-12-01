"""The evidence offsets must still point into the source as written (#636).

`locate_quote` matches quotations tolerantly of whitespace, but it returns offsets into the *original*
text, because that is what evidence is stored against. The mapping between the normalised copy and the
original is the one piece of this module a reader cannot verify by inspection — it is a loop that
collapses whitespace while remembering where each surviving character came from.

The refactor moved that loop into `_normalised_with_offsets`. These tests pin the invariant the loop
exists for, so a later "simplification" that drops the mapping fails here instead of producing evidence
whose spans silently point at the wrong characters.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from laclaugpt_data_analysis.stages.evidence import (  # noqa: E402
    _normalised_with_offsets,
    locate_quote,
)


def test_every_normalised_character_maps_back_to_its_source_offset() -> None:
    source = "Ensimmäinen   kappale.\n\nToinen\tkappale."

    normalised, offsets = _normalised_with_offsets(source)

    assert len(normalised) == len(offsets)
    for character, offset in zip(normalised, offsets, strict=True):
        original = source[offset]
        assert original.lower() == character or (character == " " and original.isspace())


def test_a_run_of_whitespace_collapses_to_its_first_character() -> None:
    """The span has to start where the whitespace starts, or the slice loses the leading space."""
    normalised, offsets = _normalised_with_offsets("a \n\t b")

    assert normalised == "a b"
    assert offsets == [0, 1, 5]


def test_case_does_not_affect_the_span() -> None:
    normalised, offsets = _normalised_with_offsets("TEKOÄLY muuttaa")

    assert normalised == "tekoäly muuttaa"
    assert offsets == list(range(len("TEKOÄLY muuttaa")))


def test_a_rewrapped_quote_still_slices_the_original_text() -> None:
    """This is the behaviour the mapping exists for: a model re-wraps, evidence still points at source."""
    source = "Hallitus esitti  uuden   lain, joka  koskee tekoälyä."
    quote = "uuden lain, joka koskee"

    start, end = locate_quote(source, quote)

    assert (start, end) != (None, None)
    assert source[start:end].split() == quote.split()


def test_the_original_exact_behaviour_is_untouched() -> None:
    source = "Suora lainaus tästä."
    quote = "Suora lainaus"

    start, end = locate_quote(source, quote)

    assert (start, end) == (0, len(quote))
    assert source[start:end] == quote
