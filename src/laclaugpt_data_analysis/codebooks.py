"""Versioned machine-readable codebooks and safe memory seeding.

Codebooks are public methodology or externally supplied private runtime inputs.
The loader validates structure, supports JSON/YAML, computes a stable content
fingerprint, and can merge layered project/arena additions without exposing the
source path in provenance.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError

from .memory.models import KIND_PREFIX, KINDS


class CodebookEntry(BaseModel):
    """One codebook entry: kind, label, aliases, definition and provenance metadata."""
    kind: str
    label: str
    aliases: list[str] = Field(default_factory=list)
    definition: str = ""
    provenance: str = ""
    language: str | None = None
    country: str | None = None
    actor_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Codebook(BaseModel):
    """Named, versioned codebook with project/arena scoping and required/optional sections."""
    codebook_id: str
    version: str
    title: str
    description: str = ""
    project: str | None = None
    arena: str | None = None
    required_sections: list[str] = Field(default_factory=list)
    optional_sections: list[str] = Field(default_factory=list)
    entries: list[CodebookEntry] = Field(default_factory=list)
    sections: dict[str, Any] = Field(default_factory=dict)

    def fingerprint(self) -> str:
        """Compute a SHA-256 digest over the fully serialised, sorted-codebook JSON payload."""
        payload = self.model_dump(mode="json", exclude_none=False)
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def provenance_snapshot(self) -> dict[str, Any]:
        """Return a compact dict with codebook identifiers, fingerprint and entry count."""
        return {
            "codebook_id": self.codebook_id,
            "version": self.version,
            "sha256": self.fingerprint(),
            "project": self.project or "",
            "arena": self.arena or "",
            "entry_count": len(self.entries),
        }


def codebook_layer_snapshot(codebook: Codebook, *, role: str) -> dict[str, Any]:
    """Identify one input layer of an effective codebook, by role.

    The merged effective codebook cannot say which layers produced a label, so
    each layer is snapshotted where it is still separable (`role="base"` for the
    public study codebook, `"overlay"` for a private addition). Issue #459: a
    reader has to be able to tell a public-only run from a public+overlay run.
    """
    return {**codebook.provenance_snapshot(), "role": role}


def entries_fingerprint(entries: Iterable[CodebookEntry]) -> str:
    """Content fingerprint of the entries a prompt actually received.

    ``Codebook.fingerprint()`` identifies a codebook *document* -- it includes the
    id, version and title -- so it cannot describe the subset that reached one
    prompt. This hashes exactly the supplied entries in a stable order, which is
    what lets a stored result say "these were the priors the model saw".
    """
    payload = [
        entry.model_dump(mode="json", exclude_none=False)
        for entry in sorted(entries, key=lambda item: (item.kind, item.label.casefold().strip()))
    ]
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def stable_codebook_id(entry: CodebookEntry) -> str:
    """Derive a deterministic memory-key from a codebook entry's kind and label."""
    if entry.kind not in KINDS:
        raise ValueError(f"unsupported memory kind: {entry.kind}")
    digest = hashlib.sha256(f"{entry.kind}:{entry.label.casefold().strip()}".encode()).hexdigest()[
        :12
    ]
    return f"{KIND_PREFIX[entry.kind]}-{digest}"


def _read_payload(path: Path) -> dict[str, Any]:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
    elif path.suffix.lower() in {".yaml", ".yml"}:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    else:
        raise ValueError("machine-readable codebooks must use JSON or YAML")
    if not isinstance(data, dict):
        raise ValueError("codebook root must be an object/mapping")
    return data


def validate_codebook(codebook: Codebook) -> list[str]:
    """Check for duplicate entries, unsupported kinds and missing required sections. Returns warnings."""
    warnings: list[str] = []
    labels: set[tuple[str, str]] = set()
    for entry in codebook.entries:
        if entry.kind not in KINDS:
            warnings.append(f"unsupported memory kind: {entry.kind}")
        key = (entry.kind, entry.label.casefold().strip())
        if key in labels:
            warnings.append(f"duplicate entry: {entry.kind}:{entry.label}")
        labels.add(key)
    missing_sections = [
        name for name in codebook.required_sections if name not in codebook.sections
    ]
    if missing_sections:
        warnings.append("missing required sections: " + ", ".join(sorted(missing_sections)))
    return warnings


def load_codebook(path: str | Path, *, strict: bool = True) -> Codebook:
    """Load and validate a JSON/YAML codebook file from disk."""
    source = Path(path)
    try:
        codebook = Codebook.model_validate(_read_payload(source))
    except (ValidationError, json.JSONDecodeError, yaml.YAMLError) as exc:
        raise ValueError(f"invalid codebook {source.name}: {exc}") from exc
    warnings = validate_codebook(codebook)
    if strict and warnings:
        raise ValueError("invalid codebook: " + "; ".join(warnings))
    return codebook


def merge_codebooks(codebooks: Iterable[Codebook], *, codebook_id: str = "effective") -> Codebook:
    """Layer several codebooks into one, later layers overriding earlier ones by (kind, label).

    Merging here is a *configuration* act: the project book plus a private overlay, in a stated order.
    It is not the identity resolution the paper describes in §3.4 operation 4, where "semantic similarity
    is insufficient grounds for merging political meanings". Do not use this function to decide that two
    labels mean the same thing — that decision belongs to a researcher, and the entries it produces stay
    provisional until reviewed.
    """
    """Combine codebooks into one effective view, without deciding any identity question.

    Later codebooks win on the same ``(kind, casefold(label))`` key, and the result carries a
    fingerprint over its inputs, so a merged view is always traceable to the versions that produced it.

    Merging is deliberately *not* the place where identities are resolved. The paper treats matching
    recurring expressions as a provisional step that must preserve original wording, contextual roles and
    competing meanings, with new entries and proposed merges staying provisional until reviewed
    (Phase 1 paper §3.4, stage 4; Palonen 2025 on contested meanings). Semantic similarity is never
    sufficient grounds to collapse two political meanings, so this function only concatenates what the
    researcher has already versioned. See ``docs/methods/RESEARCH_METHOD_GUIDE.md`` §3.
    """
    books = list(codebooks)
    if not books:
        raise ValueError("at least one codebook is required")
    merged_entries: dict[tuple[str, str], CodebookEntry] = {}
    sections: dict[str, Any] = {}
    required: list[str] = []
    optional: list[str] = []
    for book in books:
        for entry in book.entries:
            # Later layers override a matching label for this run. Shared spelling
            # alone cannot establish equivalent political meanings across arenas.
            merged_entries[(entry.kind, entry.label.casefold().strip())] = entry
        sections.update(book.sections)
        required.extend(book.required_sections)
        optional.extend(book.optional_sections)
    version_hash = hashlib.sha256(
        "|".join(book.fingerprint() for book in books).encode("utf-8")
    ).hexdigest()[:12]
    return Codebook(
        codebook_id=codebook_id,
        version=f"merged-{version_hash}",
        title="Effective merged codebook",
        description="Layered runtime codebook assembled from supplied sources.",
        project=books[-1].project or books[0].project,
        arena=books[-1].arena or books[0].arena,
        required_sections=sorted(set(required)),
        optional_sections=sorted(set(optional)),
        entries=list(merged_entries.values()),
        sections=sections,
    )


def select_codebooks(
    paths: Iterable[str | Path], *, project: str | None = None, arena: str | None = None
) -> list[Codebook]:
    """Load codebooks from disk and filter by optional project/arena constraints."""
    selected: list[Codebook] = []
    for path in paths:
        book = load_codebook(path)
        if book.project and project and book.project != project:
            continue
        if book.arena and arena and book.arena != arena:
            continue
        selected.append(book)
    return selected


def seed_memory(codebook: Codebook, store) -> list[str]:
    """Populate a memory store with all entries from one validated codebook."""
    ids: list[str] = []
    for entry in codebook.entries:
        obj_id = stable_codebook_id(entry)
        existing = store.resolve(entry.label, entry.kind)
        if existing.decision != "EXISTING":
            store.create(obj_id, entry.kind, entry.label, provenance=entry.provenance)
        for alias in entry.aliases:
            store.add_alias(obj_id, alias)
        ids.append(obj_id)
    return ids


def format_codebook_context(entries: list[CodebookEntry]) -> str:
    """Render ordered codebook labels and aliases for the analysis prompt."""
    rows = []
    for entry in entries:
        row = f"- {entry.kind}: {entry.label}"
        aliases = ", ".join(entry.aliases)
        if aliases:
            row += f" (aliases: {aliases})"
        rows.append(row)
    return "\n".join(rows)
