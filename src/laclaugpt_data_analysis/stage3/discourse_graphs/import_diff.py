"""Propose researcher edits made in a vault; never apply them (#825).

A vault is a place people think in. Diffing their edits back into the pipeline is useful only if the diff is a
*proposal*: the researcher's prose is not a parsed assertion, and a note that reads "this is really an
antagonism" is a reading offered for review, not a relation to be written into the graph.

So this module reads and compares. It returns a list of proposed changes with their evidence, and it has no
write path at all — no ``apply``, no commit, no graph mutation. Applying a proposal is a reviewed act in the
normal pipeline, not a side effect of reading a directory.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .schema import DiscourseGraph

_SAFE = str.maketrans({"/": "_", "\\": "_", ":": "_", " ": "_"})


def _slug(text: str) -> str:
    return text.translate(_SAFE)[:120]


@dataclass(frozen=True)
class ProposedChange:
    """One difference between the exported graph and what a researcher left in the vault."""

    node_id: str
    field: str
    exported: str
    found: str
    file: str
    #: Always ``True``: this module proposes, and says so on every object so a caller cannot mistake the
    #: collection for a set of applied edits.
    requires_review: bool = True


@dataclass
class VaultDiff:
    project_id: str
    changes: list[ProposedChange] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def applied(self) -> bool:
        """Never true. Present so a future caller cannot claim this object mutated anything."""
        return False


def diff_vault(graph: DiscourseGraph, target: str | Path) -> VaultDiff:
    """Compare a vault against the graph it was exported from, without changing either."""
    directory = Path(target)
    result = VaultDiff(project_id=graph.project_id)
    if not directory.is_dir():
        result.unreadable.append(f"{directory} is not a directory")
        return result

    for node in graph.nodes:
        path = directory / f"{_slug(node.kind)}-{_slug(node.id)}.md"
        if not path.is_file():
            result.missing.append(node.id)
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:  # a locked or vanishing file is reported, never guessed at
            result.unreadable.append(f"{path.name}: {error}")
            continue

        body = text.split("---", 2)[-1] if text.startswith("---") else text
        if node.text and node.text.strip() not in body:
            result.changes.append(
                ProposedChange(
                    node_id=node.id,
                    field="text",
                    exported=node.text,
                    found=_first_paragraph(body),
                    file=path.name,
                )
            )

    return result


def _first_paragraph(body: str) -> str:
    for block in body.split("\n\n"):
        stripped = block.strip()
        if stripped and not stripped.startswith(("#", "---", "- ")):
            return stripped
    return ""
