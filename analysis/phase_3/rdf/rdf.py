"""RDF graph: one entity, however many steps mention it (#675).

The point of this method is the connection the issue asks for: **the same entity seen in different
analysis steps must be one node**, not one node per step. A signifier called "tekoäly" that appears in
a phase-1 description and in a phase-2 analysis becomes a single IRI with two incoming `lgp:mentions`
edges, one from each step's document.

The output is Turtle text. It is written by hand rather than through rdflib because the vocabulary is
tiny and a researcher should be able to read the file — and because phase 3 must not add a dependency
to a phase-1/2 installation.
"""

from __future__ import annotations

from urllib.parse import quote

from ..common import Document, normalise

PREFIXES = """@prefix lgp: <https://tomitoivio.github.io/LaclauGPT/ontology#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
"""

BASE = "https://tomitoivio.github.io/LaclauGPT/entity/"


def entity_iri(name: str) -> str:
    """One IRI per normalised name, so two spellings of one entity cannot become two nodes."""
    return BASE + quote(normalise(name).replace(" ", "_"), safe="_")


def _literal(text: str) -> str:
    """A Turtle string literal with the characters that would break the syntax escaped."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def to_turtle(
    documents: list[Document],
    *,
    signifiers: list[str] = (),
    actors: list[str] = (),
) -> str:
    """Return a Turtle document: sources, their two analysis steps, and the entities they mention."""
    lines = [PREFIXES]
    seen: set[str] = set()

    for document in documents:
        source_id = document.get("source_id", "")
        if not source_id:
            continue
        source = f"lgp:source/{quote(source_id, safe='')}"
        present = [step for step in ("phase_1", "phase_2") if document.get(step)]
        lines.append(f"{source} a lgp:Source ;")
        lines.append(f"    dcterms:identifier {_literal(source_id)} ;")
        lines.append(f"    lgp:project {_literal(document.get('project_id', ''))} ;")
        for index, step in enumerate(present):
            predicate = (
                "lgp:hasSocialSemiotics" if step == "phase_1" else "lgp:hasDiscourseAnalysis"
            )
            ending = " ." if index == len(present) - 1 else " ;"
            lines.append(f"    {predicate} lgp:{step}/{quote(source_id, safe='')}{ending}")
        lines.append("")

        for step in ("phase_1", "phase_2"):
            text = document.get(step, "")
            if not text:
                continue
            step_node = f"lgp:{step}/{quote(source_id, safe='')}"
            lines.append(
                f"{step_node} a lgp:{'SocialSemiotics' if step == 'phase_1' else 'DiscourseAnalysis'} ;"
            )
            lines.append(f"    lgp:about {source} .")
            lines.append("")
            for name in [*signifiers, *actors]:
                if normalise(name) not in normalise(text):
                    continue
                kind = "Signifier" if name in signifiers else "Actor"
                iri = entity_iri(name)
                if iri not in seen:
                    lines.append(f"{iri} a lgp:{kind} ;")
                    lines.append(f"    skos:prefLabel {_literal(name)} .")
                    seen.add(iri)
                lines.append(f"{step_node} lgp:mentions {iri} .")

        lines.append("")

    return "\n".join(lines).replace("\n\n\n", "\n\n")
