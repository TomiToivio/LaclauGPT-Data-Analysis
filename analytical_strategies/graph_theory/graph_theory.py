"""Graph theory: typed nodes and edges, a validated projection, and deterministic graph measures.

This strategy turns one record into a small typed graph — nodes with a kind, edges with a relation — and
then *checks and measures it deterministically*: every edge endpoint must exist as a node, and the
measures (degree, in/out counts, edge-type counts) are computed by this module, not by the model.

That split is the point of the strategy in a repository that already has an `AnalyticalGraph` contract
(`knowledge_graph.py`): a model may propose nodes and relations, but a graph is a formal object with
invariants, and an edge to a node that does not exist is a bug rather than an interpretation. The
projection is deliberately conservative — no inferred edges, no transitive closure, no similarity fill —
and it is expressed as RDF-style triples so that ontology interoperability stays possible without
bumping the shared graph schema.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.strategies import StrategyDefinition, StrategyOutput  # noqa: E402
from laclaugpt_data_analysis.strategies.cli import main  # noqa: E402

NodeKind = Literal[
    "actor", "collective", "institution", "concept", "document", "device", "event", "other"
]
EdgeRelation = Literal[
    "mentions", "supports", "opposes", "enables", "constrains", "part_of", "associated_with"
]


class GraphNode(StrategyOutput):
    """One typed node, with the span that puts it in the record."""

    node_id: str = Field(min_length=1)
    kind: NodeKind = "other"
    label: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class GraphEdge(StrategyOutput):
    """One typed edge between two nodes that must both exist."""

    source: str = Field(min_length=1)
    relation: EdgeRelation = "associated_with"
    target: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class GraphTheoryOutput(StrategyOutput):
    """The proposed graph plus the deterministic projection and measures over it."""

    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    projection: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""


class GraphIntegrityError(ValueError):
    """An edge points at a node that does not exist: a formal defect, not an interpretation."""


def project(
    output: GraphTheoryOutput, *, base_uri: str = "https://data.laclaugpt.local/graph/"
) -> dict[str, Any]:
    """Validate node identity and return triples plus measures, all computed here.

    A model may propose the graph; it may not decide whether the graph is well formed. Any dangling edge
    raises, which turns the record into a stored failure instead of a graph with a hole in it.
    """
    known = {node.node_id for node in output.nodes}
    if len(known) != len(output.nodes):
        raise GraphIntegrityError("duplicate node_id in the proposed graph")
    for edge in output.edges:
        for endpoint in (edge.source, edge.target):
            if endpoint not in known:
                raise GraphIntegrityError(f"edge endpoint {endpoint!r} is not a node")

    out_degree: Counter = Counter()
    in_degree: Counter = Counter()
    relations: Counter = Counter()
    triples: list[list[str]] = []
    for edge in output.edges:
        out_degree[edge.source] += 1
        in_degree[edge.target] += 1
        relations[edge.relation] += 1
        triples.append(
            [f"{base_uri}{edge.source}", f"laclaugpt:{edge.relation}", f"{base_uri}{edge.target}"]
        )

    return {
        "base_uri": base_uri,
        "nodes": len(output.nodes),
        "edges": len(output.edges),
        "node_kinds": dict(Counter(node.kind for node in output.nodes)),
        "relation_types": dict(relations),
        "out_degree": dict(sorted(out_degree.items())),
        "in_degree": dict(sorted(in_degree.items())),
        "isolated_nodes": sorted(known - set(out_degree) - set(in_degree)),
        "triples": triples,
        "computed": "deterministic; validated and derived only from the nodes and edges above",
        "limits": [
            "no transitive closure",
            "no inferred edges",
            "no similarity fill",
            "endpoints must exist",
        ],
    }


def finalise(output: StrategyOutput) -> StrategyOutput:
    """Fill the projection deterministically, overriding anything the model wrote there."""
    if not isinstance(output, GraphTheoryOutput):
        raise TypeError("graph_theory postprocess expects GraphTheoryOutput")
    return output.model_copy(update={"projection": project(output)})


PROMPT = """You are a graph-theory research instrument. Read one record and propose its typed graph.

Rules for nodes:
- A node is something the text treats as an entity: an actor, a collective, an institution, a concept, a
  document, a device, an event. `node_id` must be a short machine-safe handle (lowercase, underscores),
  unique within the record. `label` is the text's own wording.
Rules for edges:
- Both endpoints must be nodes you defined. An edge to anything else is a defect, not an inference.
- Use only the relations in the schema. `associated_with` is the weakest claim and the honest default
  when the text simply puts two things together.
- Never add an edge to complete a pattern, to connect an isolated node, or because two things are
  plausible associates.
Other rules:
1. Quote verbatim from SOURCE sections for every node and edge.
2. Leave `projection` empty; it is computed deterministically after your answer.
3. Do not state a causal claim: `enables` and `constrains` record what the text says, not what is true.
4. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`.
"""

STRATEGY = StrategyDefinition(
    name="graph_theory",
    version="0.1.0",
    title="Graph theory: a validated typed graph with deterministic measures",
    prompt=PROMPT,
    output_model=GraphTheoryOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
    postprocess=finalise,
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
