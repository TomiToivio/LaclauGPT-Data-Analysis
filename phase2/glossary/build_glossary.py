"""Generate the Stage 2 discourse-theory glossary, so the YAML cannot be wrong by hand."""

from pathlib import Path

import yaml

TERMS = [
    (
        "articulation",
        "A practice linking elements such that their identities are modified by the practice.",
        "Hegemony and Socialist Strategy, p. 105",
        "What does each linked term come to mean here that it did not mean apart?",
        "core",
    ),
    (
        "discourse",
        "The structured totality resulting from articulatory practice, including utterances, institutions and practices.",
        "Hegemony and Socialist Strategy, p. 105",
        "Which relations give this practice its meaning?",
        "core",
    ),
    (
        "element",
        "A difference that is not discursively articulated.",
        "Hegemony and Socialist Strategy, p. 105",
        "Is its position actually unfixed in this material, or merely absent from the sample?",
        "core",
    ),
    (
        "moment",
        "A differential position insofar as it appears articulated within a discourse.",
        "Hegemony and Socialist Strategy, p. 105",
        "Which configuration fixes it, and for whom?",
        "core",
    ),
    (
        "field_of_discursivity",
        "The surplus of meaning that prevents any discourse from closing.",
        "Hegemony and Socialist Strategy, p. 96",
        "Which alternative articulation can the evidence identify?",
        "core",
    ),
    (
        "nodal_point",
        "A privileged discursive point around which meaning is partially fixed.",
        "Hegemony and Socialist Strategy, p. 112",
        "Which other terms acquire their meaning through it?",
        "core",
    ),
    (
        "antagonism",
        "A relation in which an other appears as blocking an identity's constitution.",
        "Hegemony and Socialist Strategy, ch. 3",
        "What identity is blocked, and by whom?",
        "core",
    ),
    (
        "frontier",
        "The division that organises political space around a blockage.",
        "On Populist Reason, ch. 4",
        "Which two sides does it produce, and who is placed where?",
        "core",
    ),
    (
        "hegemony",
        "A contingent articulation through which a particular project assumes a wider representative function.",
        "Hegemony and Socialist Strategy, ch. 3",
        "What claim to generality is made, and what independent evidence shows uptake, institutionalisation or resistance?",
        "core",
    ),
    (
        "democratic_demand",
        "An isolated claim addressed to a power.",
        "On Populist Reason, p. 86",
        "What is sought, from whom, and is its satisfaction known?",
        "core",
    ),
    (
        "popular_demand",
        "A demand inscribed in an equivalential chain.",
        "On Populist Reason, p. 86",
        "Why do these demands go together for this speaker?",
        "core",
    ),
    (
        "equivalence_and_difference",
        "Equivalence links distinct demands through a shared opposition while their contents persist; difference keeps them separate.",
        "On Populist Reason, ch. 4",
        "Which distinctions survive the link?",
        "core",
    ),
    (
        "popular_identity",
        "A collective subject formed when a part claims to represent a wider community under a common name.",
        "On Populist Reason, p. 86",
        "Who is included under the name, and who is left outside?",
        "core",
    ),
    (
        "empty_signifier",
        "A particular signifier whose content recedes as it represents a wider chain or an absent fullness.",
        "On Populist Reason, ch. 4",
        "What does it promise beyond its particular demand?",
        "core",
    ),
    (
        "floating_signifier",
        "A signifier whose fixation is contested between rival articulations.",
        "On Populist Reason, ch. 5",
        "What are the competing constructions, and whose are they?",
        "core",
    ),
    (
        "heterogeneity",
        "What resists incorporation into a given space of representation.",
        "On Populist Reason, ch. 5",
        "Which demands escape the two-sided map? Missing data alone proves nothing.",
        "core",
    ),
    (
        "dislocation",
        "A disruption of an existing order that leaves identities unsettled and opens the space for articulation.",
        "Hegemony and Socialist Strategy, ch. 3, with On Populist Reason ch. 4",
        "What stopped working, for whom, and is the blockage presented as shared?",
        "core",
    ),
    (
        "representation",
        "The process by which a representative's identity and the represented's are both transformed.",
        "On Populist Reason, ch. 6",
        "What changes in the represented when they acquire a representative or a name?",
        "core",
    ),
    (
        "affective_investment",
        "The attachment by which a name or object comes to embody a desired fullness.",
        "On Populist Reason, chs. 4-5",
        "What attachment is publicly performed, and to what object?",
        "core",
    ),
    (
        "agonism",
        "Conflict between adversaries who share an association and contest its direction.",
        "Mouffe, The Democratic Paradox (2000); On the Political (2005)",
        "Does the speaker grant the opponent standing to contest power?",
        "extension",
    ),
]

document = {
    "version": "discourse-theory-glossary-2026-12-09",
    "status": "proposed",
    "issue": "TomiToivio/LaclauGPT-Data-Analysis#782",
    "note": (
        "Definitions from Laclau and Mouffe; the coding test is a proposed decision, not doctrine. Page "
        "numbers are those verified in issue #782 against the printed editions and are not re-derived "
        "here. agonism is an extension from Mouffe's later work and is not required by the core."
    ),
    "citation_source": "page and chapter references as verified in issue #782",
    "terms": [
        {"id": t, "definition": d, "citation": c, "coding_test": k, "scope": s}
        for t, d, c, k, s in TERMS
    ],
}

target = Path(__file__).parent / "discourse_theory_v1.yaml"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(
    yaml.safe_dump(document, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8"
)
print("wrote", target, "terms:", len(TERMS))
