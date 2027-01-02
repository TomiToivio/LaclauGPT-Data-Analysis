"""
Phase 3d — one graph linking the entities found by every step (optional).

Each phase names things: phase 1 modes and participants, phase 2 signifiers and
demands, DNA actors and concepts, SNA identities, controversy issues. The same thing
often appears in several phases under the same name. This module puts all of them in
one graph and draws a line between the ones that look like the same thing, so you can
ask "what else has been said about this?" across the whole analysis.

Output is N-Triples: one triple per line, plain text, no library needed. Load it in
any RDF tool, or just grep it.

Nothing here is inferred or interpreted: entities are quoted as the phases named them,
and a cross-phase line means "same label after normalisation", which is a hint for a
human to check, not a claim of identity. That is why the link is skos:closeMatch.
"""

import re

PHASE = "https://laclaugpt.local/phase/"
TERM = "https://laclaugpt.local/term/"
SKOS = "http://www.w3.org/2004/02/skos/core#closeMatch"


def normalise(label):
    """Lowercase, drop articles and punctuation, squash spaces. 'The EU' == 'eu'."""
    text = str(label).strip().lower()
    text = re.sub(r"^(the|a|an)\s+", "", text)
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def slug(label):
    """A stable, readable identifier for a label."""
    return re.sub(r"[^a-z0-9]+", "-", normalise(label)).strip("-") or "unnamed"


def entities(results):
    """Collect (phase, label, source_id) from every phase that produced one."""
    found = []

    for item in results.get("phase1", []):
        source = item.get("id", "")
        for value in item.get("result", {}).get("participants", []):
            found.append(("phase1", value, source))
        for value in item.get("result", {}).get("modes", []):
            found.append(("phase1", value, source))

    for item in results.get("phase2", []):
        source = item.get("id", "")
        result = item.get("result", {})
        for value in result.get("demands", []) + result.get("nodal_points", []):
            found.append(("phase2", value, source))
        for value in result.get("empty_signifiers", []):
            found.append(("phase2", value, source))

    for statement in results.get("dna", {}).get("statements", []):
        found.append(("dna", statement.get("actor", ""), ""))
        found.append(("dna", statement.get("concept", ""), ""))

    for identity in results.get("sna", {}).get("identities", []):
        found.append(("sna", identity.get("name", ""), ""))

    for actor in results.get("controversy", {}).get("actors", []):
        found.append(("controversy", actor.get("name", ""), ""))

    return [
        (phase, str(label).strip(), source) for phase, label, source in found if str(label).strip()
    ]


def triples(results):
    """Build the triples: one node per phase-and-label, plus closeMatch across phases."""
    found = entities(results)
    lines = []

    seen = {}
    for phase, label, source in found:
        node = PHASE + phase + "/" + slug(label)
        if node in seen:
            continue
        seen[node] = normalise(label)
        lines.append((node, "http://www.w3.org/1999/02/22-rdf-syntax-ns#type", TERM + "Entity"))
        lines.append((node, TERM + "label", literal(label)))
        lines.append((node, TERM + "phase", literal(phase)))
        if source:
            lines.append((node, TERM + "source", literal(source)))

    # The same label seen by two different phases: one line each way, for readability.
    by_label = {}
    for node, label in seen.items():
        by_label.setdefault(label, []).append(node)
    for nodes in by_label.values():
        for left in nodes:
            for right in nodes:
                if left < right:
                    lines.append((left, SKOS, right))

    return lines


def analyse(results):
    """Return the graph as triples plus a short count, ready to be written out."""
    graph = triples(results)
    links = [line for line in graph if line[1] == SKOS]
    return {"triples": graph, "count": len(graph), "cross_phase_links": len(links)}


def literal(text):
    """A quoted string with the characters N-Triples does not allow left as they are."""
    safe = str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return '"' + safe + '"'


def to_ntriples(graph):
    """Render triples as one line per statement."""
    return "\n".join(f"<{s}> <{p}> {o} ." for s, p, o in graph) + "\n"
