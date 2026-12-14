"""Check the discourse-theory term → field map against the code it claims to describe (#370).

The map (``term_field_map_v1.yaml``) is only worth having if it cannot lie. This module resolves every
``stage2`` path against the locked Stage 2 model and every ``canonical`` path against the canonical
analysis section, so a renamed enum value or a removed field fails the test suite instead of leaving a
document that quietly describes a schema that no longer exists.

It also holds the December rule the map encodes: a term either maps to a field that exists, or it is
declared ``partial``/``absent`` with the gap named — the smallest fix, the affected interface, whether
approval would be needed and the test that covers it. ``absent`` is a legitimate, deliberate answer.

Nothing here edits the locked core, adds a field or activates Stage 2.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

#: The map sits beside this module, next to the glossary it annotates.
DEFAULT_PATH = Path(__file__).parent / "term_field_map_v1.yaml"

STATUSES = ("mapped", "fully_carried", "partial", "absent", "extension")
GAP_KEYS = ("smallest_fix", "affected_interface", "approval", "test")
APPROVAL_VALUES = ("needed", "not_requested", "granted")

_REQUIRED_TOP_LEVEL = (
    "version",
    "issue",
    "glossary",
    "locked_core",
    "epistemic_states",
    "issue_terms",
    "terms",
    "gaps",
)


class FieldMapError(ValueError):
    """The map, the glossary or a schema disagree."""


def load_map(path: Path | None = None) -> dict[str, Any]:
    """Read the map and check its own shape before any schema work."""
    document = yaml.safe_load((path or DEFAULT_PATH).read_text(encoding="utf-8"))
    for key in _REQUIRED_TOP_LEVEL:
        if key not in document:
            raise FieldMapError(f"term map is missing {key!r}")
    seen: set[str] = set()
    for term in document["terms"]:
        name = str(term.get("id") or "").strip()
        if not name:
            raise FieldMapError("term map entry without an id")
        if name in seen:
            raise FieldMapError(f"duplicate term mapping {name!r}")
        seen.add(name)
        if term.get("status") not in STATUSES:
            raise FieldMapError(f"{name}: status must be one of {STATUSES}")
    return document


def _deref(schema: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    """Follow ``$ref`` and pick the non-null branch of an optional field."""
    node = schema
    for _ in range(10):
        if "$ref" in node:
            name = str(node["$ref"]).rsplit("/", 1)[-1]
            if name not in defs:
                raise FieldMapError(f"unresolvable $ref {node['$ref']!r}")
            node = defs[name]
            continue
        branches = node.get("anyOf") or node.get("oneOf")
        if branches:
            non_null = [branch for branch in branches if branch.get("type") != "null"]
            if non_null:
                node = non_null[0]
                continue
        return node
    raise FieldMapError("schema nesting too deep to resolve")


def resolve(schema: dict[str, Any], expression: str) -> dict[str, Any]:
    """Resolve ``a.b[].c == "value"`` to the schema node it names.

    Raises :class:`FieldMapError` when a property, a list or an allowed value does not exist: a map
    entry that points at nothing is the failure mode this function exists to catch.
    """
    path, _, expected = expression.partition("==")
    expected = expected.strip().strip('"')
    defs = schema.get("$defs") or {}
    node: dict[str, Any] = schema
    for token in [part for part in path.strip().split(".") if part]:
        node = _deref(node, defs)
        is_list = token.endswith("[]")
        name = token[:-2] if is_list else token
        if name:
            properties = node.get("properties") or {}
            if name not in properties:
                raise FieldMapError(f"{expression!r}: no property {name!r}")
            node = _deref(properties[name], defs)
        if is_list:
            if node.get("type") != "array":
                raise FieldMapError(f"{expression!r}: {name or 'item'!r} is not a list")
            node = _deref(node.get("items") or {}, defs)
    node = _deref(node, defs)
    if expected:
        allowed = node.get("enum") or ([node["const"]] if "const" in node else [])
        if expected not in allowed:
            raise FieldMapError(
                f"{expression!r}: {expected!r} is not one of {allowed or 'no allowed values'}"
            )
    return node


def stage2_schema() -> dict[str, Any]:
    """The locked Stage 2 model's JSON schema, imported read-only through phase2.schema."""
    from phase2.schema import DiscourseAnalysis

    return DiscourseAnalysis.model_json_schema()


def canonical_schema() -> dict[str, Any]:
    """The canonical analysis record's JSON schema (src/laclaugpt_data_analysis/canonical.py)."""
    from laclaugpt_data_analysis.canonical import AnalysisSection

    return AnalysisSection.model_json_schema()


def _canonical_path(expression: str) -> str:
    path = expression.strip()
    return path[len("analysis.") :] if path.startswith("analysis.") else path


def check(document: dict[str, Any] | None = None) -> list[str]:
    """Return every disagreement found; an empty list means the map matches the code."""
    document = document or load_map()
    problems: list[str] = []
    stage2 = stage2_schema()
    canonical = canonical_schema()

    from phase2.glossary import load_glossary

    glossary_terms = {term["id"] for term in load_glossary()["terms"]}
    mapped_terms = {term["id"] for term in document["terms"]}

    for term in document["terms"]:
        name = term["id"]
        if name in glossary_terms:
            pass
        elif not term.get("glossary_gap"):
            problems.append(f"{name}: not in the glossary and not declared as a glossary gap")

        if term["status"] in {"mapped", "fully_carried"}:
            if not term.get("stage2") or not term.get("canonical"):
                problems.append(
                    f"{name}: {term['status']} terms need both a stage2 and a canonical field"
                )
            if term["status"] == "fully_carried" and term.get("gap"):
                problems.append(f"{name}: fully_carried term must not declare a gap")
        for key in ("stage2", "canonical"):
            expression = term.get(key)
            if not expression:
                continue
            try:
                if key == "stage2":
                    resolve(stage2, expression)
                else:
                    resolve(canonical, _canonical_path(expression))
            except FieldMapError as exc:
                problems.append(f"{name}: {key} field does not exist — {exc}")

        if term["status"] in {"partial", "absent"}:
            gap = term.get("gap")
            if not isinstance(gap, dict):
                problems.append(f"{name}: a {term['status']} term must declare its gap")
                continue
            missing = [key for key in GAP_KEYS if str(gap.get(key) or "").strip() == ""]
            if missing:
                problems.append(f"{name}: gap is missing {missing}")
            if gap.get("approval") not in APPROVAL_VALUES:
                problems.append(f"{name}: gap approval must be one of {APPROVAL_VALUES}")

    for name in document["issue_terms"]:
        if name not in mapped_terms:
            problems.append(f"issue term {name!r} has no mapping")
    for term in glossary_terms - mapped_terms:
        problems.append(f"glossary term {term!r} is not mapped")
    for gap in document["gaps"]:
        unknown = [term for term in gap.get("terms") or [] if term not in mapped_terms]
        if unknown:
            problems.append(f"gap {gap.get('id')!r} names unknown terms {unknown}")
    return problems
