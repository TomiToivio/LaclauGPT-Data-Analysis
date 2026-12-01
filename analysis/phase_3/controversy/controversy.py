"""Controversy analysis: where two declared poles are set against each other (#675).

A *controversy candidate* is a pair of declared terms that appear in the same document **and** whose
analysis contains a contrast marker ("but", "however", "opposition", "antagonism", "mutta",
"vastakkain"). The marker is what separates "both were mentioned" from "they were put against each
other" — weakly, and only as a screening step. The output is a list of places to read, not a verdict
that a controversy exists.

This is deliberately not a sentiment or stance model: deciding who is right, who attacked whom, or how
intense a conflict is, is not something this code can know.
"""

from __future__ import annotations

import re

from ..common import Document, documents_with, mentions, normalise

#: Words that mark a contrast in the languages this corpus actually uses. A document must contain one
#: for its pair to count, so the result is a screening list rather than a co-occurrence dump.
#: Connectives and verbs of opposition. Nouns that can *name* an actor — "opposition", "antagonism" —
#: are deliberately absent: a document that contains the word "opposition" because one of the tracked
#: actors is called that is not thereby a controversy, and including it made every co-mention match.
CONTRAST_MARKERS = (
    "but",
    "however",
    "whereas",
    "versus",
    "against",
    "opposes",
    "mutta",
    "vastakkain",
    "vastustaa",
    "vastakkainasettelu",
    "kritikoi",
)


def _has_contrast(text: str, terms: list[str]) -> str:
    """The first contrast marker in the sentences that mention the terms, or an empty string."""
    lowered = normalise(text)
    for marker in CONTRAST_MARKERS:
        if re.search(rf"(?<!\w){re.escape(marker)}(?!\w)", lowered):
            return marker
    return ""


def analyse_controversies(
    documents: list[Document],
    terms: list[str],
    *,
    field: str = "phase_2",
) -> list[dict]:
    """Return one entry per candidate pair, with the documents and the marker that produced it."""
    findings: list[dict] = []
    for index, left in enumerate(terms):
        for right in terms[index + 1 :]:
            ids = documents_with(documents, [left, right], field)
            marked = [
                {
                    "source_id": document.get("source_id", ""),
                    "marker": marker,
                }
                for document in documents
                if document.get("source_id") in ids
                and (marker := _has_contrast(document.get(field, ""), [left, right]))
            ]
            if marked:
                findings.append(
                    {
                        "terms": [left, right],
                        "documents": len(marked),
                        "evidence": marked,
                    }
                )
    findings.sort(key=lambda item: (-item["documents"], item["terms"]))
    return findings


def mentions_any(text: str, terms: list[str]) -> bool:
    """Small helper kept public because a caller displaying a finding often needs the same test."""
    return any(mentions(text, term) for term in terms)
