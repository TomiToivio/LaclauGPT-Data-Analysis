"""Read the shared codebook (format version 1) — issue #222.

Analysis, Collection and Visualization must resolve the *same* identifiers to the same labels. This module
is the Analysis side of that contract: it loads a codebook written to `LaclauGPT/codebooks/README.md` and
answers three questions — which arenas are active, what an id is called in a language, and what it means.

It does not interpret, score or classify. It is a reader.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

FORMAT_VERSION = "1"
ARENAS = ("elites", "parliamentary", "grassroots")
LANGS = ("english", "finnish")


@dataclass(frozen=True)
class Entry:
    id: str
    kind: str
    blocks: Mapping[str, Mapping[str, Any]]

    def label(self, lang: str = "english") -> str:
        block = self.blocks.get(lang) or {}
        return str(block.get("label") or block.get("signified") or self.id)

    def definition(self, lang: str = "english") -> str:
        block = self.blocks.get(lang) or {}
        return str(block.get("definition") or "")


@dataclass(frozen=True)
class CanonicalCodebook:
    codebook_id: str
    version: str
    arenas: tuple[str, ...]
    pause_other_arenas: bool
    entries: Mapping[str, Entry]

    def label(self, entry_id: str, lang: str = "english") -> str:
        entry = self.entries.get(entry_id)
        return entry.label(lang) if entry else entry_id

    def definition(self, entry_id: str, lang: str = "english") -> str:
        entry = self.entries.get(entry_id)
        return entry.definition(lang) if entry else ""

    def arena_active(self, arena: Any) -> bool:
        if not self.pause_other_arenas:
            return True
        return str(arena or "").strip() in self.arenas


def load_codebook(path: str | Path) -> CanonicalCodebook:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, Mapping):
        raise ValueError(f"{path}: codebook must be a mapping")
    if str(data.get("format_version")) != FORMAT_VERSION:
        raise ValueError(f"{path}: unsupported codebook format {data.get('format_version')!r}")
    entries: dict[str, Entry] = {}
    for raw in data.get("entries") or []:
        if not isinstance(raw, Mapping):
            raise ValueError(f"{path}: every entry must be a mapping")
        entry_id = str(raw.get("id") or "")
        if not entry_id:
            raise ValueError(f"{path}: entry without id")
        if entry_id in entries:
            raise ValueError(f"{path}: duplicate id {entry_id!r}")
        blocks = {lang: raw.get(lang) for lang in LANGS if isinstance(raw.get(lang), Mapping)}
        entries[entry_id] = Entry(id=entry_id, kind=str(raw.get("kind") or ""), blocks=blocks)
    scope = data.get("scope") or {}
    arenas = scope.get("arenas") or list(ARENAS)
    unknown = [a for a in arenas if a not in ARENAS]
    if unknown:
        raise ValueError(f"{path}: unknown arena(s) {unknown}")
    return CanonicalCodebook(
        codebook_id=str(data.get("codebook_id") or ""),
        version=str(data.get("version") or ""),
        arenas=tuple(str(a) for a in arenas),
        pause_other_arenas=bool(scope.get("pause_other_arenas", True)),
        entries=entries,
    )


def record_arena(record: Mapping[str, Any]) -> str:
    """The arena a canonical record carries, wherever the writer put it."""
    direct = record.get("arena")
    if direct:
        return str(direct)
    source = record.get("source") or {}
    if isinstance(source, Mapping):
        raw = source.get("raw_metadata") or {}
        if isinstance(raw, Mapping) and raw.get("arena"):
            return str(raw["arena"])
    return ""


def filter_records_by_scope(
    records: list[Mapping[str, Any]], book: CanonicalCodebook
) -> tuple[list[Mapping[str, Any]], list[Mapping[str, Any]]]:
    """Split queued/backlog records into (active, paused) by the codebook's arena scope.

    This is the backlog half of the rule Collection applies to the manifest: a record whose arena
    is out of scope is not analysed while the scope excludes it, and it is not deleted — resuming
    the arena puts it back in the queue (#222).
    """
    active: list[Mapping[str, Any]] = []
    paused: list[Mapping[str, Any]] = []
    for record in records:
        (active if book.arena_active(record_arena(record)) else paused).append(record)
    return active, paused


def describe_annotation(
    annotation: Mapping[str, Any], book: CanonicalCodebook, lang: str = "english"
) -> dict[str, str]:
    """Resolve a Phase 1 annotation to its label and the codebook that defines it.

    The annotation carries the entry id it was coded with; this returns the label, the definition and
    the codebook id and version, so a displayed annotation is traceable to the source record and to the
    vocabulary version that produced it.
    """
    entry_id = str(annotation.get("entry_id") or annotation.get("concept_id") or "")
    return {
        "entry_id": entry_id,
        "label": book.label(entry_id, lang),
        "definition": book.definition(entry_id, lang),
        "codebook_id": book.codebook_id,
        "codebook_version": book.version,
        "language": lang,
        "source_url": str(annotation.get("source_url") or ""),
    }
