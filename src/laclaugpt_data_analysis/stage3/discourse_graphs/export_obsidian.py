"""Local Obsidian-vault export of a Discourse Graph (#259).

One Markdown file per node, with YAML frontmatter and wikilinks for relations, so the pilot can be checked in
the actual Discourse Graphs plugin rather than in our own renderer.

Deliberately local-only: the writer refuses any path that is not a plain local directory, because "export to
vault" and "synchronise to a cloud folder" are different acts and only the first was approved.
"""

from __future__ import annotations

from pathlib import Path

from .schema import DiscourseGraph

_SAFE = str.maketrans({"/": "_", "\\": "_", ":": "_", " ": "_"})


def _slug(text: str) -> str:
    return text.translate(_SAFE)[:120]


def _frontmatter(
    node_id: str,
    kind: str,
    layer: str,
    project_id: str,
    evidence: tuple[str, ...],
    review_state: str,
    run_id: str,
) -> str:
    lines = [
        "---",
        f"id: {node_id}",
        f"kind: {kind}",
        f"layer: {layer}",
        f"project: {project_id}",
        f"review_state: {review_state}",
    ]
    if run_id:
        lines.append(f"run: {run_id}")
    if evidence:
        lines.append("evidence:")
        lines.extend(f"  - {item}" for item in evidence)
    lines.append("generated_by: LaclauGPT")
    lines.append("---")
    return "\n".join(lines)


def export_vault(graph: DiscourseGraph, target: str | Path) -> dict[str, object]:
    """Write the graph as an Obsidian vault. Returns a small manifest."""
    directory = Path(target)
    if directory.exists() and not directory.is_dir():
        raise ValueError(f"vault target is not a directory: {directory}")
    directory.mkdir(parents=True, exist_ok=True)

    by_source: dict[str, list[tuple[str, str]]] = {}
    for edge in graph.edges:
        by_source.setdefault(edge.source, []).append((edge.relation, edge.target))

    written = 0
    for node in graph.nodes:
        body = [
            _frontmatter(
                node.id,
                node.kind,
                node.layer,
                node.project_id,
                node.evidence_ids,
                node.review_state,
                node.run_id,
            ),
            "",
            f"# {node.label or node.id}",
            "",
        ]
        if node.text:
            body.extend([node.text, ""])
        relations = by_source.get(node.id, [])
        if relations:
            body.append("## Relations")
            body.extend(f"- {relation} → [[{_slug(target)}]]" for relation, target in relations)
            body.append("")
        if node.alternatives:
            body.append("## Alternative readings")
            body.extend(f"- {item}" for item in node.alternatives)
            body.append("")
        if node.limitations:
            body.append("## Limitations")
            body.extend(f"- {item}" for item in node.limitations)
            body.append("")
        (directory / f"{_slug(node.kind)}-{_slug(node.id)}.md").write_text(
            "\n".join(body), encoding="utf-8"
        )
        written += 1

    index = [
        "---",
        "generated_by: LaclauGPT",
        f"project: {graph.project_id}",
        f"schema: {graph.schema_version}",
        "---",
        "",
        "# Discourse graph",
        "",
        f"{len(graph.nodes)} nodes, {len(graph.edges)} relations.",
        "",
    ]
    if graph.unmapped:
        index.extend(["## Not exported", ""])
        index.extend(f"- {item}" for item in graph.unmapped)
        index.append("")
    if graph.limitations:
        index.extend(["## Limitations", ""])
        index.extend(f"- {item}" for item in graph.limitations)
        index.append("")
    (directory / "index.md").write_text("\n".join(index), encoding="utf-8")

    return {
        "vault": str(directory),
        "files": written + 1,
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "unmapped": len(graph.unmapped),
    }
