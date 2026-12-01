"""RDF graph of evidence-linked entities across analysis steps.

Exact normalized label and type matches are review candidates, not identity.
No embedding service, external knowledge graph or automatic entity merging.
"""

import hashlib
import json
import unicodedata

from pydantic import BaseModel, Field

from ..evidence import Evidence, extract

PROMPT = """Extract named entities explicitly present in each individual step.
Return label, kind (person, organization, place, concept, or other), evidence.
Use the exact label appearing in the quoted evidence; separate occurrences
in different steps. Do not guess identities or introduce external entities."""

BASE = "https://laclaugpt.site/vocab/"


class Entity(BaseModel):
    label: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    evidence: Evidence


def normalized(label: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", label).casefold().split())


def iri(*parts: str) -> str:
    digest = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
    return f"<{BASE}id/{digest}>"


def literal(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def run(corpus: dict, analyze) -> str:
    rows = extract(analyze, PROMPT, corpus, Entity)
    triples = set()
    groups = {}
    for row in rows:
        ref = row["evidence"]
        label, kind = row["label"], normalized(row["kind"])
        if not normalized(label) or normalized(label) not in normalized(ref["quote"]):
            raise ValueError("Entity label not found in evidence")
        node = iri(ref["source_id"], ref["step"], kind, label)
        for predicate, value in {
            "label": label,
            "kind": kind,
            "source": ref["source_id"],
            "step": ref["step"],
            "evidence": ref["quote"],
        }.items():
            triples.add(f"{node} <{BASE}{predicate}> {literal(value)} .")
        groups.setdefault((kind, normalized(label)), set()).add((node, ref["step"]))
    for occurrences in groups.values():
        for left, left_step in occurrences:
            for right, right_step in occurrences:
                if left < right and left_step != right_step:
                    triples.add(f"{left} <{BASE}possibleMatch> {right} .")
    return "\n".join(sorted(triples)) + ("\n" if triples else "")
