"""Shared helpers for the optional phase-3 methods (#675).

Phase 3 is optional. Everything here is boring on purpose: normalising a name, counting how often two
names occur in the same document, finding the phrases a model quoted. No statistical model, no
dependency, nothing a researcher cannot read in one sitting.

The vocabulary — the signifiers and actors phase 3 tracks — is **declared by the researcher**, not
guessed by the code. `quoted_phrases()` offers a starting point: the phrases the analyses themselves
put in quotation marks. That is a suggestion for a human to read, never an automatic taxonomy.
"""

from __future__ import annotations

import re
import unicodedata

#: A document as phase 3 receives it: one source, with what phase 1 and phase 2 wrote about it.
Document = dict[str, str]


def normalise(name: str) -> str:
    """The key two spellings of one name share: case-folded, trimmed, inner whitespace collapsed."""
    text = unicodedata.normalize("NFC", str(name)).strip().casefold()
    return re.sub(r"\s+", " ", text)


def mentions(text: str, name: str) -> bool:
    """Whether ``name`` occurs in ``text`` as a whole phrase, ignoring case and spacing.

    Whole-phrase matching matters: a signifier called "vasemmisto" must not be counted because
    "vasemmistoliitto" appears. Finnish compounds make a naive substring search look productive and be
    wrong.
    """
    needle = normalise(name)
    if not needle:
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalise(text)) is not None


def co_occurrence(
    documents: list[Document], vocabulary: list[str], field: str
) -> dict[tuple[str, str], int]:
    """How many documents mention each pair of vocabulary items, in one field of the document.

    Both names must appear in the same document: that is what makes a connection a *discourse*
    connection rather than a list of two independent mentions. The pair is keyed in declared order, so
    a caller can recognise the terms it asked for.
    """
    weights: dict[tuple[str, str], int] = {}
    for document in documents:
        text = document.get(field, "")
        present = [name for name in vocabulary if mentions(text, name)]
        for index, left in enumerate(present):
            for right in present[index + 1 :]:
                weights[(left, right)] = weights.get((left, right), 0) + 1
    return weights


def documents_with(documents: list[Document], names: list[str], field: str) -> list[str]:
    """The ids of documents that mention every one of ``names`` — the evidence for an edge or a pair."""
    return [
        document.get("source_id", "")
        for document in documents
        if all(mentions(document.get(field, ""), name) for name in names)
    ]


_QUOTED = re.compile(r"[“\"«']([^”\"»']{3,80})[”\"»']")


def quoted_phrases(text: str) -> list[str]:
    """The short phrases a text puts in quotation marks, de-duplicated and in order of appearance.

    This is how a researcher finds candidate signifiers cheaply: the analyses quote the wording that
    mattered. It is a reading aid, not a classifier — nothing downstream treats these as validated.
    """
    seen: list[str] = []
    for match in _QUOTED.finditer(text):
        phrase = match.group(1).strip()
        if phrase and phrase not in seen:
            seen.append(phrase)
    return seen
