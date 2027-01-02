"""Researcher-grounded EP24 codebooks (#1049).

`load_private_codebooks` normalises the three private codebook files (common, Finland,
Poland) into one entry list with a combined hash and fails closed on ambiguous aliases;
`match_codebook` finds the entries whose label or alias occurs in a text, restricted to
the row's country plus COMMON.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ..roihu_common import sha256_text
from .records import clean


def _book_item(item: dict[str, Any], kind: str, country: str) -> dict[str, Any] | None:
    label = clean(item.get("label") or item.get("name") or item.get("canonical"))
    if not label:
        return None
    aliases = item.get("aliases") or item.get("surface_forms") or []
    if isinstance(aliases, str):
        aliases = [aliases]
    return {
        "id": clean(item.get("id")) or sha256_text(f"{country}|{kind}|{label.casefold()}")[:16],
        "kind": clean(item.get("kind")) or kind,
        "label": label,
        "aliases": [clean(value) for value in aliases if clean(value)],
        "country": clean(item.get("country")) or country,
        "status": clean(item.get("status")) or "researcher-grounded",
        "provenance": item.get("provenance") or item.get("source") or "private-researcher",
    }


def load_private_codebooks(paths: dict[str, Path]) -> tuple[list[dict[str, Any]], str]:
    entries: list[dict[str, Any]] = []
    hashes: list[str] = []
    for country, key in (
        ("COMMON", "common_codebook"),
        ("FI", "fi_codebook"),
        ("PL", "pl_codebook"),
    ):
        path = paths[key]
        payload = json.loads(path.read_text(encoding="utf-8"))
        hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
        candidates: list[tuple[str, dict[str, Any]]] = []
        for item in payload.get("entries", []) or []:
            if isinstance(item, dict):
                candidates.append((clean(item.get("kind")) or "concept", item))
        for field, kind in (
            ("entities", "entity"),
            ("themes", "theme"),
            ("signifiers", "signifier"),
            ("actors", "entity"),
        ):
            for item in payload.get(field, []) or []:
                candidates.append((kind, {"label": item} if isinstance(item, str) else item))
        for kind, item in candidates:
            if isinstance(item, dict):
                normalized = _book_item(item, kind, country)
                if normalized:
                    entries.append(normalized)
    alias_index: dict[str, set[str]] = {}
    for entry in entries:
        for form in [entry["label"], *entry["aliases"]]:
            alias_index.setdefault(form.casefold(), set()).add(entry["id"])
    collisions = sorted(key for key, ids in alias_index.items() if len(ids) > 1)
    if collisions:
        raise ValueError("Ambiguous EP24 codebook aliases: " + ", ".join(collisions[:20]))
    return entries, sha256_text("|".join(hashes))


def match_codebook(
    text: str, entries: list[dict[str, Any]], *, country: str
) -> list[dict[str, Any]]:
    haystack = text.casefold()
    output: list[dict[str, Any]] = []
    for entry in entries:
        if clean(entry.get("country")).upper() not in {"", "COMMON", country.upper()}:
            continue
        hit = next(
            (form for form in [entry["label"], *entry["aliases"]] if form.casefold() in haystack),
            None,
        )
        if hit:
            output.append(
                {
                    "id": entry["id"],
                    "kind": entry["kind"],
                    "label": entry["label"],
                    "matched_surface": hit,
                    "status": entry["status"],
                    "provenance": entry["provenance"],
                }
            )
    return output
