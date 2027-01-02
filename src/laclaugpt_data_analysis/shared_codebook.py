"""Read the shared codebook format (#222) for Phase 1, and find a sign's matched form in a source.

The shared codebook in the umbrella repo (`codebooks/`, format version 1) is the single place a
sign is defined: one stable id, an English and a Finnish label, a definition, and the signifiers
grouped as icons, indices and symbols. This module does two things with it:

1. converts the signs into the entry shape the Phase 1 codebook already uses, so the same id is
   visible in both places; and
2. finds the signifiers in a record's text and returns where they matched, so a Phase 1
   annotation can say *this form, at this place, under this codebook version*.

It reads; it does not edit. Nothing here decides what a sign means in a text — a matched form is
a candidate, and the empty/floating-signifier reading remains an analytical result, not a lexical
one.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import yaml

SIGNIFIER_GROUPS = ("icons", "indices", "symbols")


class SharedCodebookError(ValueError):
    """The file is not a shared codebook this module can read."""


@dataclass(frozen=True)
class SignEntry:
    """One sign from the shared Phase 1 codebook — id, bilingual labels, definitions and signifier groups."""

    id: str
    labels: dict[str, str] = field(default_factory=dict)
    definitions: dict[str, str] = field(default_factory=dict)
    wikipedia: dict[str, str] = field(default_factory=dict)
    signifiers: dict[str, list[str]] = field(default_factory=dict)

    def label(self, language: str = "en") -> str:
        """Return the sign's English (or specified-language) label, falling back to ``id``."""
        return self.labels.get(language) or self.labels.get("en") or self.id

    def definition(self, language: str = "en") -> str:
        """Return the sign's definition in the requested language, empty string if missing."""
        return self.definitions.get(language) or self.definitions.get("en") or ""

    def forms(self, language: str | None = None) -> list[tuple[str, str]]:
        """(form, group) pairs; the group is icon, index or symbol."""
        pairs: list[tuple[str, str]] = []
        for group in SIGNIFIER_GROUPS:
            for form in self.signifiers.get(group) or []:
                text = str(form).strip()
                if text:
                    pairs.append((text, group.rstrip("s")))
        return pairs


@dataclass(frozen=True)
class SharedCodebook:
    """A versioned shared codebook — ids, arena restrictions and lookup by sign entry id."""

    codebook_id: str
    version: str
    format_version: str
    arenas: tuple[str, ...] = ()
    pause_other_arenas: bool = True
    entries: tuple[SignEntry, ...] = ()

    def by_id(self, entry_id: str) -> SignEntry | None:
        """Look up a sign entry by its stable id in this codebook."""
        for entry in self.entries:
            if entry.id == entry_id:
                return entry
        return None

    def arena_active(self, arena: str | None) -> bool:
        """Check whether the given arena is active in this codebook (respects pause_other_arenas)."""
        if not self.arenas or not self.pause_other_arenas:
            return True
        return bool(arena) and str(arena) in self.arenas


@dataclass(frozen=True)
class SignMatch:
    """One matched signifier — which entry, which form, char-span, group and provenance."""
    entry_id: str
    matched_form: str
    start: int
    end: int
    signifier_group: str
    codebook_id: str
    codebook_version: str

    def as_annotation(
        self, book: SharedCodebook, source_url: str, language: str = "en"
    ) -> dict[str, Any]:
        """A Phase 1 annotation: the form and where it is, plus the label and version to display."""
        entry = book.by_id(self.entry_id)
        return {
            "entry_id": self.entry_id,
            "label": entry.label(language) if entry else self.entry_id,
            "matched_form": self.matched_form,
            "signifier_group": self.signifier_group,
            "location": {"kind": "char_span", "start": self.start, "end": self.end},
            "source_url": source_url,
            "codebook_id": self.codebook_id,
            "codebook_version": self.codebook_version,
            "display": f"{entry.label(language) if entry else self.entry_id} "
            f"({self.codebook_id} {self.codebook_version})",
        }


def _group_forms(block: Any, group: str) -> list[str]:
    """Signifiers under `signifiers:`, with a flat `symbols:` etc. accepted as well."""
    if not isinstance(block, dict):
        return []
    values: list[Any] = []
    nested = block.get("signifiers")
    if isinstance(nested, dict):
        values.extend(nested.get(group) or [])
    values.extend(block.get(group) or [])
    return [str(v) for v in values]


def _labels(block: Any, key: str) -> tuple[str, str, str]:
    if isinstance(block, str):
        return block, "", ""
    if not isinstance(block, dict):
        return "", "", ""
    label = str(block.get("signified") or block.get("label") or "").strip()
    definition = str(block.get("definition") or "").strip()
    wikipedia = str(block.get("wikipedia") or "").strip()
    return label, definition, wikipedia


def load_shared_codebook(path: str | Path) -> SharedCodebook:
    """Load and validate a version 1 shared codebook from YAML — enforces format_version, ids and no dupes."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SharedCodebookError("shared codebook must be a mapping")
    if str(data.get("format_version")) != "1":
        raise SharedCodebookError(f"unsupported format_version {data.get('format_version')!r}")
    codebook_id = str(data.get("codebook_id") or "").strip()
    version = str(data.get("version") or "").strip()
    if not codebook_id or not version:
        raise SharedCodebookError("codebook_id and version are required")

    scope = data.get("scope") or {}
    arenas = tuple(str(a) for a in (scope.get("arenas") or []))

    entries: list[SignEntry] = []
    seen: set[str] = set()
    for raw in data.get("entries") or []:
        if str(raw.get("kind")) != "sign":
            continue
        entry_id = str(raw.get("id") or "").strip()
        if not entry_id:
            raise SharedCodebookError("a sign entry has no id")
        if entry_id in seen:
            raise SharedCodebookError(f"duplicate entry id {entry_id!r}")
        seen.add(entry_id)
        english, finnish = raw.get("english") or {}, raw.get("finnish") or {}
        en_label, en_def, en_wiki = _labels(english, "signified")
        fi_label, fi_def, fi_wiki = _labels(finnish, "signified")
        signifiers: dict[str, list[str]] = {}
        for group in SIGNIFIER_GROUPS:
            merged = _group_forms(english, group) + _group_forms(finnish, group)
            signifiers[group] = [str(v) for v in merged if str(v).strip()]
        entries.append(
            SignEntry(
                id=entry_id,
                labels={"en": en_label, "fi": fi_label} if en_label or fi_label else {},
                definitions={"en": en_def, "fi": fi_def} if en_def or fi_def else {},
                wikipedia={"en": en_wiki, "fi": fi_wiki} if en_wiki or fi_wiki else {},
                signifiers=signifiers,
            )
        )
    return SharedCodebook(
        codebook_id=codebook_id,
        version=version,
        format_version="1",
        arenas=arenas,
        pause_other_arenas=bool(scope.get("pause_other_arenas", True)),
        entries=tuple(entries),
    )


def scan_signifiers(
    text: str,
    book: SharedCodebook,
    *,
    language: str = "en",
    entry_ids: Iterable[str] | None = None,
) -> list[SignMatch]:
    """Every signifier occurrence, longest form first, non-overlapping, in text order."""
    wanted = set(entry_ids) if entry_ids is not None else None
    pairs: list[tuple[str, str, str]] = []
    for entry in book.entries:
        if wanted is not None and entry.id not in wanted:
            continue
        for form, group in entry.forms(language):
            pairs.append((form, entry.id, group))
    # Longest first so "super intelligence" wins over "intelligence" at the same position.
    pairs.sort(key=lambda item: (-len(item[0]), item[0]))

    taken = [False] * len(text)
    matches: list[SignMatch] = []
    for form, entry_id, group in pairs:
        pattern = re.compile(rf"(?<!\w){re.escape(form)}(?!\w)", re.IGNORECASE)
        for hit in pattern.finditer(text):
            start, end = hit.start(), hit.end()
            if any(taken[start:end]):
                continue
            for index in range(start, end):
                taken[index] = True
            matches.append(
                SignMatch(
                    entry_id=entry_id,
                    matched_form=hit.group(0),
                    start=start,
                    end=end,
                    signifier_group=group,
                    codebook_id=book.codebook_id,
                    codebook_version=book.version,
                )
            )
    matches.sort(key=lambda m: (m.start, -m.end))
    return matches


def phase1_entries(book: SharedCodebook, *, language: str = "en") -> list[dict[str, Any]]:
    """The same signs in the Phase 1 codebook's entry shape, id preserved in metadata."""
    out: list[dict[str, Any]] = []
    for entry in book.entries:
        out.append(
            {
                "id": f"sign.{entry.id}",
                "label": entry.label(language),
                "aliases": [form for form, _ in entry.forms(language)],
                "definition": entry.definition(language),
                "provenance": f"{book.codebook_id} {book.version}",
                "metadata": {
                    "shared_entry_id": entry.id,
                    "codebook_id": book.codebook_id,
                    "codebook_version": book.version,
                    "wikipedia": entry.wikipedia,
                },
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    """CLI — scan shared-codebook signifiers in text, or print Phase 1 entry conversion."""
    parser = argparse.ArgumentParser(
        description="Find shared-codebook signifiers in a text (#222)."
    )
    parser.add_argument("--codebook", required=True)
    parser.add_argument("--text", default=None, help="text; omit to read stdin")
    parser.add_argument("--language", default="en", choices=["en", "fi"])
    parser.add_argument("--source-url", default="")
    parser.add_argument(
        "--entries", action="store_true", help="print the Phase 1 entry conversion instead"
    )
    args = parser.parse_args(argv)

    book = load_shared_codebook(args.codebook)
    if args.entries:
        print(
            json.dumps(phase1_entries(book, language=args.language), ensure_ascii=False, indent=2)
        )
        return 0
    text = args.text if args.text is not None else sys.stdin.read()
    annotations = [
        m.as_annotation(book, args.source_url, args.language)
        for m in scan_signifiers(text, book, language=args.language)
    ]
    print(json.dumps(annotations, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
