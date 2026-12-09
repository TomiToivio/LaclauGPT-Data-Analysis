"""Signifier candidates for the Stage 0 relevance check (#841, #273).

The list is not written here. It is read from the shared codebook's `kind: sign` entries — the same
ids Collection searches with and Stage 1 annotates against — so a sign that exists in one module
exists in the others. A hard-coded list in this file would be a fourth vocabulary to keep in sync.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

#: The signifier groups the codebook uses. All of them count: an icon and an index can carry the
#: same political sign as a symbol.
GROUPS = ("symbols", "icons", "indices")


@dataclass(frozen=True)
class Signifier:
    entry_id: str
    language: str
    surface: str


@dataclass(frozen=True)
class SignifierList:
    codebook_id: str
    version: str
    languages: tuple[str, ...] = ()
    items: tuple[Signifier, ...] = field(default_factory=tuple)

    def by_id(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for item in self.items:
            out.setdefault(item.entry_id, []).append(item.surface)
        return out

    def prompt_block(self, language: str | None = None) -> str:
        lines = []
        for entry_id in self.by_id():
            picked = [
                s.surface
                for s in self.items
                if s.entry_id == entry_id and (language in (None, s.language))
            ]
            if picked:
                lines.append(f"- {entry_id}: " + ", ".join(sorted(set(picked))))
        return "\n".join(lines)


def load_signifiers(path: str | Path) -> SignifierList:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("signifier source must be a shared codebook mapping")
    codebook_id = str(data.get("codebook_id") or "").strip()
    version = str(data.get("version") or "").strip()
    if not codebook_id or not version:
        raise ValueError("signifier source needs codebook_id and version")

    items: list[Signifier] = []
    for entry in data.get("entries") or []:
        if str(entry.get("kind")) != "sign":
            continue
        entry_id = str(entry.get("id") or "").strip()
        if not entry_id:
            continue
        for language, key in (("en", "english"), ("fi", "finnish")):
            block = entry.get(key) or {}
            if not isinstance(block, dict):
                continue
            nested = block.get("signifiers")
            groups = nested if isinstance(nested, dict) else block
            for group in GROUPS:
                for surface in (groups.get(group) or []) if isinstance(groups, dict) else []:
                    text = str(surface).strip()
                    if text:
                        items.append(Signifier(entry_id=entry_id, language=language, surface=text))
    languages = tuple(sorted({item.language for item in items}))
    return SignifierList(
        codebook_id=codebook_id, version=version, languages=languages, items=tuple(items)
    )


def as_json(signifiers: SignifierList) -> dict[str, Any]:
    return {
        "codebook_id": signifiers.codebook_id,
        "version": signifiers.version,
        "languages": list(signifiers.languages),
        "count": len(signifiers.items),
    }
