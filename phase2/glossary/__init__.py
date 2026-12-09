"""Load the versioned discourse-theory glossary and attach it to a Stage 2 prompt (issue #782).

The system prompt in ``phase2/contract_v2.py`` says "Apply the accompanying versioned glossary" — this
module is what makes that sentence true. It is deliberately small:

* the glossary is a data file, so a paper and a prompt quote the same definition;
* attaching it is explicit, so the prompt still renders project-neutrally without it;
* the attached block names the version, because a coding decision made under one glossary and audited
  under another is unauditable.

Nothing here activates Stage 2. The module is a review artefact.
"""

from __future__ import annotations

from pathlib import Path

import yaml

#: The glossary sits beside this module: phase2/glossary/discourse_theory_v1.yaml.
DEFAULT_PATH = Path(__file__).parent / "discourse_theory_v1.yaml"


def load_glossary(path: Path | None = None) -> dict:
    """Return the glossary document, with the fields the renderer and tests rely on checked."""
    document = yaml.safe_load((path or DEFAULT_PATH).read_text(encoding="utf-8"))
    for key in ("version", "terms", "status"):
        if key not in document:
            raise ValueError(f"glossary is missing {key!r}")
    seen: set[str] = set()
    for term in document["terms"]:
        for field in ("id", "definition", "citation", "coding_test", "scope"):
            if not str(term.get(field) or "").strip():
                raise ValueError(f"glossary term {term.get('id')!r} lacks {field!r}")
        if term["id"] in seen:
            raise ValueError(f"duplicate glossary term {term['id']!r}")
        seen.add(term["id"])
    return document


def render_glossary(document: dict, *, include_extensions: bool = False) -> str:
    """Render the glossary as the block a prompt or a memo may cite.

    ``scope: extension`` terms (agonism) are left out by default: they come from Mouffe's later work,
    and a prompt that quietly widens the theoretical vocabulary is not the one that was reviewed.
    """
    lines = [f"Glossary {document['version']} (status: {document['status']})."]
    for term in document["terms"]:
        if term["scope"] != "core" and not include_extensions:
            continue
        lines.append(
            f"- {term['id']}: {term['definition']} [{term['citation']}] "
            f"Coding test: {term['coding_test']}"
        )
    return "\n".join(lines)


def attach_glossary(
    prompt: str, *, glossary: dict | None = None, include_extensions: bool = False
) -> str:
    """Append the glossary block to a rendered prompt, leaving the prompt itself untouched."""
    document = glossary or load_glossary()
    return (
        f"{prompt.rstrip()}\n\n{render_glossary(document, include_extensions=include_extensions)}\n"
    )
