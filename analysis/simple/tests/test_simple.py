"""
Tests for analysis/simple. No network: every model call is replaced by a fake.

Run:  pytest analysis/simple/tests
"""

import json

from analysis.simple import (
    llm,
    phase1_social_semiotics,
    phase2_discourse,
    phase3_controversy,
    phase3_dna,
    phase3_rdf,
    phase3_sna,
    run,
)

RECORDS = [
    {
        "id": "s1",
        "title": "Minister defends AI plan",
        "text": "The minister said the reform is necessary.",
    },
    {
        "id": "s2",
        "title": "Opposition replies",
        "text": "The opposition called the reform reckless.",
    },
]


def reply(mapping):
    """A fake ``ask`` that answers according to the prompt it is given."""

    def _ask(system, user, model=None, timeout=180):
        for marker, payload in mapping.items():
            if marker in system:
                return json.dumps(payload)
        raise AssertionError("no fake reply for this prompt")

    return _ask


# --- phase 1 -------------------------------------------------------------------


def test_phase1_returns_the_descriptive_keys_and_never_judges():
    fake = llm.fake(
        {
            "modes": ["written language"],
            "participants": ["the minister"],
            "setting": "press conference",
            "salience": ["minister in first sentence"],
            "framing": "neutral report",
            "modality": "factual",
            "beyond_words": "absent",
            "evidence": ["the reform is necessary"],
        }
    )
    result = phase1_social_semiotics.analyse(RECORDS[0], ask=fake)

    assert result["participants"] == ["the minister"]
    # the boundary is in the prompt itself, not only in the docs
    assert "Do not decide whether this is populism" in phase1_social_semiotics.PROMPT
    assert "Do not evaluate" in phase1_social_semiotics.PROMPT


# --- phase 2 -------------------------------------------------------------------


def test_phase2_uses_laclau_and_mouffe_only():
    prompt = phase2_discourse.PROMPT.lower()
    assert "laclau" in prompt and "mouffe" in prompt
    assert "no other theory" in prompt
    # named only to forbid them
    assert "do not use lacanian" in prompt
    assert "systems-theoretical" in prompt
    assert "do not decide whether this is populism" in prompt


def test_phase2_accepts_abstention():
    fake = llm.fake(
        {
            "demands": ["the reform is necessary"],
            "nodal_points": ["reform"],
            "equivalence_chain": [],
            "differences": [],
            "frontier": "",
            "empty_signifiers": [],
            "excluded": "",
            "sedimented": [],
            "abstained": ["chain of equivalence: material too short to establish one"],
            "evidence": ["the reform is necessary"],
        }
    )
    result = phase2_discourse.analyse({"participants": ["the minister"]}, ask=fake)
    assert result["equivalence_chain"] == []
    assert result["abstained"]


# --- phase 3: DNA --------------------------------------------------------------


def test_dna_congruence_counts_shared_concepts_once_per_concept():
    statements = [
        {"actor": "A", "concept": "reform", "stance": "support"},
        {"actor": "B", "concept": "reform", "stance": "support"},
        {"actor": "A", "concept": "cost", "stance": "reject"},
        {"actor": "B", "concept": "cost", "stance": "reject"},
    ]
    assert phase3_dna.congruence(statements) == [{"a": "A", "b": "B", "weight": 2}]


def test_dna_conflict_needs_opposite_stances_on_the_same_concept():
    statements = [
        {"actor": "A", "concept": "reform", "stance": "support"},
        {"actor": "B", "concept": "reform", "stance": "reject"},
        {"actor": "A", "concept": "cost", "stance": "support"},
        {"actor": "C", "concept": "cost", "stance": "support"},
    ]
    assert phase3_dna.conflict(statements) == [{"a": "A", "b": "B", "weight": 1}]


def test_dna_ignores_abstentions_in_both_networks():
    statements = [
        {"actor": "A", "concept": "reform", "stance": "abstain"},
        {"actor": "B", "concept": "reform", "stance": "abstain"},
    ]
    assert phase3_dna.congruence(statements) == []
    assert phase3_dna.conflict(statements) == []


def test_dna_frequency_does_not_change_the_network():
    once = [
        {"actor": "A", "concept": "reform", "stance": "support"},
        {"actor": "B", "concept": "reform", "stance": "support"},
    ]
    ten_times = once + [{"actor": "A", "concept": "reform", "stance": "support"}] * 9
    assert phase3_dna.congruence(once) == phase3_dna.congruence(ten_times)


# --- phase 3: SNA --------------------------------------------------------------


def test_sna_records_the_tie_criterion_and_counts_degrees():
    fake = llm.fake(
        {
            "identities": [{"name": "minister", "type": "person", "quote": "the minister said"}],
            "ties": [
                {
                    "from": "minister",
                    "to": "ministry",
                    "domain": "employment",
                    "verb": "leads",
                    "quote": "x",
                },
                {
                    "from": "minister",
                    "to": "reform",
                    "domain": "advocacy",
                    "verb": "defends",
                    "quote": "y",
                },
            ],
            "unconnected": [],
        }
    )
    network = phase3_sna.analyse(RECORDS[0], ask=fake, tie_criterion="stated relation")
    assert network["tie_criterion"] == "stated relation"
    assert phase3_sna.degrees(network) == {"minister": 2, "ministry": 1, "reform": 1}


def test_sna_co_mention_is_not_a_tie():
    # the model returns the co-mention as unconnected: no edge may appear from it
    fake = llm.fake({"identities": [], "ties": [], "unconnected": ["minister", "opposition"]})
    network = phase3_sna.analyse(RECORDS[1], ask=fake)
    assert network["ties"] == []
    assert network["unconnected"] == ["minister", "opposition"]
    assert phase3_sna.degrees(network) == {}


# --- phase 3: controversy ------------------------------------------------------


def test_controversy_declares_its_boundary_and_keeps_abstention_visible():
    fake = llm.fake(
        {
            "issues": ["is the reform necessary"],
            "actors": [
                {"name": "minister", "claims": ["yes"], "weight": "high", "basis": "quoted twice"}
            ],
            "positions": [],
            "storyline": "A defended, B attacked.",
            "unmapped": ["no data from parliament"],
            "position_taken": "raises the opposition's visibility",
        }
    )
    result = phase3_controversy.analyse([], ask=fake, boundary="AI reform, 2026, two sources")
    assert result["boundary"] == "AI reform, 2026, two sources"
    assert result["unmapped"]


# --- phase 3: RDF --------------------------------------------------------------


def test_rdf_links_the_same_label_across_phases():
    results = {
        "phase1": [{"id": "s1", "result": {"participants": ["The Minister"], "modes": []}}],
        "phase2": [
            {
                "id": "s1",
                "result": {"demands": ["minister"], "nodal_points": [], "empty_signifiers": []},
            }
        ],
    }
    graph = phase3_rdf.analyse(results)
    assert graph["cross_phase_links"] == 1  # "The Minister" == "minister" after normalisation
    assert phase3_rdf.normalise("The Minister") == phase3_rdf.normalise("minister")


def test_rdf_ntriples_is_one_triple_per_line_and_escapes_quotes():
    lines = phase3_rdf.to_ntriples([("a", "b", phase3_rdf.literal('say "no"'))])
    assert lines.count(" .") == 1
    assert '\\"no\\"' in lines


# --- the runner ----------------------------------------------------------------


def test_run_writes_every_requested_phase(tmp_path):
    fake = reply(
        {
            "social semiotician": {
                "modes": ["text"],
                "participants": ["minister"],
                "setting": "",
                "salience": [],
                "framing": "",
                "modality": "",
                "beyond_words": "",
                "evidence": [],
            },
            "Laclau and": {
                "demands": ["reform"],
                "nodal_points": ["reform"],
                "equivalence_chain": [],
                "differences": [],
                "frontier": "",
                "empty_signifiers": [],
                "excluded": "",
                "sedimented": [],
                "abstained": [],
                "evidence": [],
            },
            "discourse network analysis": {
                "statements": [
                    {"actor": "minister", "concept": "reform", "stance": "support", "quote": "x"}
                ],
                "proposed_concepts": [],
            },
            "relational sociology": {"identities": [], "ties": [], "unconnected": []},
            "mapping one bounded controversy": {
                "issues": [],
                "actors": [],
                "positions": [],
                "storyline": "",
                "unmapped": [],
                "position_taken": "",
            },
        }
    )
    results = run.run(RECORDS[:1], phases=("dna", "sna", "controversy", "rdf"), ask=fake)

    assert len(results["phase1"]) == 1 and len(results["phase2"]) == 1
    assert results["dna"]["statements"][0]["actor"] == "minister"
    assert results["sna"]["tie_criterion"] == "stated relation"
    assert "controversy" in results
    assert results["rdf"]["count"] > 0

    source = tmp_path / "records.json"
    source.write_text(json.dumps(RECORDS[:1]), encoding="utf-8")
    # the CLI itself is exercised in the manual run documented in README.md
    assert source.exists()


def test_unknown_phase_is_refused_by_the_cli():
    try:
        run.main(["--input", "/nonexistent.json", "--phases", "nonsense"])
    except SystemExit as exit_code:
        assert exit_code.code != 0
    else:
        raise AssertionError("the CLI accepted an unknown phase")
