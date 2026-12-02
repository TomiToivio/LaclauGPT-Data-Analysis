"""
Phase 3a — discourse network analysis (optional).

Turns a phase-2 reading into statements, then builds the two classic networks by
plain counting. The counting is deliberately separate from the model call, so the
maths can be tested without a model.

Grounding: Leifeld (2017) The Oxford Handbook of Political Networks, ch. 25;
Leifeld (2020) Politics and Governance 8(2): 180-183. Details in
analysis/phase_3/extensions/dna/METHODOLOGY.md.

A statement is four things: actor, concept, agreement (support/reject), time.
Two actors are *congruent* when they take the same stance on the same concept, and in
*conflict* when they take opposite stances on it. That is the whole method.
"""

import json

from . import llm

PROMPT = """You are coding statements for a discourse network analysis (Leifeld 2017).

From the discourse analysis you are given, extract statements. A statement is one
actor taking one stance on one concept.

Rules:
- Use the actor names exactly as the material names them.
- Use the concepts already present in the analysis; do not invent a new vocabulary.
  If something important is missing, list it in `proposed_concepts` instead.
- stance is "support" or "reject". If the stance is unclear, conditional, mixed, or
  merely mentioned, use "abstain" and say why in `reason`.
- Quote the material for every statement. No quote, no statement.
- Do not count how often something is said. Record what is said, not how often.
- Do not interpret: no coalitions, no polarization, no ideology labels.

Return JSON with exactly these keys:
{"statements": [{"actor": "..", "concept": "..", "stance": "support|reject|abstain",
                 "quote": "..", "reason": ".."}],
 "proposed_concepts": [..]}"""


def analyse(phase2, ask=llm.ask):
    """Extract statements from a phase-2 reading."""
    user = "Discourse analysis:\n" + json.dumps(phase2, indent=2, ensure_ascii=False)
    return llm.parse_json(ask(PROMPT, user))


def congruence(statements):
    """Who agrees with whom. Two actors are linked once per shared concept and stance."""
    taken = {}
    for s in statements:
        if s.get("stance") in {"support", "reject"}:
            taken.setdefault((s["concept"], s["stance"]), set()).add(s["actor"])

    weights = {}
    for actors in taken.values():
        for a in sorted(actors):
            for b in sorted(actors):
                if a < b:
                    weights[(a, b)] = weights.get((a, b), 0) + 1
    return [{"a": a, "b": b, "weight": w} for (a, b), w in sorted(weights.items())]


def conflict(statements):
    """Who opposes whom. Two actors are linked once per concept they judge oppositely."""
    by_concept = {}
    for s in statements:
        if s.get("stance") in {"support", "reject"}:
            by_concept.setdefault(s["concept"], {"support": set(), "reject": set()})
            by_concept[s["concept"]][s["stance"]].add(s["actor"])

    weights = {}
    for sides in by_concept.values():
        for a in sorted(sides["support"]):
            for b in sorted(sides["reject"]):
                key = (a, b) if a < b else (b, a)
                weights[key] = weights.get(key, 0) + 1
    return [{"a": a, "b": b, "weight": w} for (a, b), w in sorted(weights.items())]
