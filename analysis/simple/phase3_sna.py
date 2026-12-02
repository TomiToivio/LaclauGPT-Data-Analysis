"""
Phase 3b — social network analysis (optional).

Finds identities and the ties between them, then reports who is related to whom.
The extraction asks a model; the counting is plain Python so it can be tested.

Grounding: White, Identity and Control (2008). Details in
analysis/phase_3/extensions/sna/METHODOLOGY.md.

Three rules from White, all of which an automatic extractor breaks by default:
  - an identity is a source of action, not just a person (p. 26);
  - a tie is a relation carried by a story, not a co-mention (p. 44);
  - the rule that says what counts as a tie is part of the result (p. 45).
"""

import json

from . import llm

PROMPT = """You are coding a social network from a document, following Harrison White's
relational sociology (Identity and Control, 2008).

Find identities and the ties between them.

An identity is any entity the text treats as a source of action, stance, membership,
ownership or responsibility: a person, an organisation, an agency, a party, a group,
a named position. A topic, place or hashtag is not an identity unless the text itself
treats it as acting.

A tie is a relation, not a co-mention. Only create an edge when the text says or
clearly implies that one identity does something to, with, for or against another.
Two identities in one sentence is not a tie. If identities appear together with no
relation, put them in `unconnected` instead.

Rules:
- Give every tie a domain: funding, regulation, electoral, employment, coalition,
  opposition, blame, or another short label. The same pair may have ties in several
  domains; those are separate edges.
- Give every tie a verb ("funds", "regulates", "accuses") and the shortest quote that
  shows the relation. No quote, no edge.
- Do not interpret the structure: no centrality, communities, influence or power
  ranking. That comes later and is somebody else's claim.

Return JSON with exactly these keys:
{"identities": [{"name": "..", "type": "person|organisation|..", "quote": ".."}],
 "ties": [{"from": "..", "to": "..", "domain": "..", "verb": "..", "quote": ".."}],
 "unconnected": [".."]}"""


def analyse(source, ask=llm.ask, tie_criterion="stated relation"):
    """Extract identities and ties. ``tie_criterion`` records what counted as a tie."""
    user = (
        "Tie criterion for this study: " + tie_criterion + "\n\n"
        "Source id: " + str(source.get("id", "")) + "\n"
        "Text:\n" + source.get("text", "")
    )
    result = llm.parse_json(ask(PROMPT, user))
    result["tie_criterion"] = tie_criterion
    return result


def degrees(network):
    """How many ties touch each identity, counting each domain separately."""
    counts = {}
    for tie in network.get("ties", []):
        counts[tie["from"]] = counts.get(tie["from"], 0) + 1
        counts[tie["to"]] = counts.get(tie["to"], 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))
