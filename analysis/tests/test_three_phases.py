"""The three phases must run as one readable chain, and the optional methods must switch (#675).

These tests use a fake model, so they run everywhere and describe the whole system: phase 1 writes a
description, phase 2 interprets it, phase 3 turns the pair into graphs — or does not, when switched
off. The last group checks the property that is easy to lose: a method that is off must leave no
artefact and cost no work.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "analysis"))

from phase_3 import (  # noqa: E402
    analyse_controversies,
    build_discourse_network,
    build_social_network,
    to_turtle,
)
from phase_3.common import mentions, quoted_phrases  # noqa: E402
from run import CONFIG, _phases_override, run  # noqa: E402

PHASE_1_TEXT = (
    "The item reports a government bill on artificial intelligence and an opposition objection that "
    "oversight is too thin. Observation: the claims are attributed to institutional positions. "
    "Interpretation: the contrast between government and opposition organises the item. "
    "Limitations: no audience response is available."
)
PHASE_2_TEXT = (
    'The nodal point is "tekoäly". A chain of equivalence links "kilpailukyky" to "perusoikeudet", '
    "but the opposition sets them against the government. Antagonism: government versus opposition."
)


def fake_model(prompt: str, content: str) -> str:
    """A model that answers the two phases differently, so the chain is visible in the artefacts.

    The phases are told apart by the theory each one names: only the Laclauian step mentions Laclau.
    """
    return PHASE_2_TEXT if "laclau" in prompt.lower() else PHASE_1_TEXT


ITEMS = [
    {"source_id": "a", "project_id": "ai26", "text": "Hallitus esittää lakia. Oppositio kritisoi."},
    {
        "source_id": "b",
        "project_id": "ai26",
        "text": "Kilpailukyky ja perusoikeudet keskustelussa.",
    },
]


def test_all_three_phases_run_and_write_their_artefacts(tmp_path):
    summary = run(
        ITEMS,
        analyze=fake_model,
        workdir=tmp_path,
        config={
            "signifiers": ["tekoäly", "kilpailukyky"],
            "actors": ["government", "opposition"],
            "phase_3": {"dna": True, "sna": True, "controversy": True, "rdf": True},
        },
    )

    assert summary["failures"] == []
    assert summary["ran"] == [
        "phase_1",
        "phase_2",
        "phase_3.dna",
        "phase_3.sna",
        "phase_3.controversy",
        "phase_3.rdf",
    ]
    for name in ("dna.json", "sna.json", "controversy.json", "graph.ttl"):
        assert (tmp_path / "phase_3" / name).exists(), name


def test_phase_2_reads_what_phase_1_wrote(tmp_path):
    run(ITEMS, analyze=fake_model, workdir=tmp_path, config={"signifiers": [], "phase_3": {}})

    import sqlite3

    rows = (
        sqlite3.connect(tmp_path / "phase_2.sqlite3")
        .execute("SELECT output FROM step_results")
        .fetchall()
    )
    assert rows and json.loads(rows[0][0])["analysis"] == PHASE_2_TEXT


def test_a_switched_off_method_leaves_no_file_and_no_summary_entry(tmp_path):
    summary = run(
        ITEMS,
        analyze=fake_model,
        workdir=tmp_path,
        config={"phase_3": {"dna": False, "sna": False, "controversy": False, "rdf": False}},
    )

    assert summary["ran"] == ["phase_1", "phase_2"]
    assert not (tmp_path / "phase_3").exists() or not any((tmp_path / "phase_3").iterdir())


def test_the_default_switchboard_matches_the_documented_one():
    assert CONFIG["phase_1"] is True and CONFIG["phase_2"] is True
    assert set(CONFIG["phase_3"]) == {"dna", "sna", "controversy", "rdf"}


def test_a_document_without_a_phase_1_analysis_is_not_sent_to_phase_2(tmp_path):
    """An empty description would give the model nothing to interpret, and it would still answer."""
    summary = run(
        [{"source_id": "c", "project_id": "ai26", "text": ""}],
        analyze=fake_model,
        workdir=tmp_path,
        config={"phase_3": {}},
    )

    assert any("no phase-1 analysis" in failure for failure in summary["failures"])
    assert summary["documents"] == 0


def test_dna_counts_one_edge_per_pair_of_declared_signifiers():
    documents = [
        {"source_id": "a", "phase_2": "tekoäly ja kilpailukyky"},
        {"source_id": "b", "phase_2": "tekoäly"},
    ]

    graph = build_discourse_network(documents, ["tekoäly", "kilpailukyky"])

    assert len(graph["edges"]) == 1
    edge = graph["edges"][0]
    assert {edge["source"], edge["target"]} == {"tekoäly", "kilpailukyky"}
    assert edge["weight"] == 1 and edge["documents"] == ["a"]
    assert graph["nodes"][1] == {"id": "kilpailukyky", "documents": 1}


def test_whole_phrase_matching_keeps_compounds_apart():
    """ "vasemmisto" is not mentioned by "vasemmistoliitto" — Finnish compounds make that a real risk."""
    assert mentions("Vasemmistoliitto esittää", "vasemmisto") is False
    assert mentions("Vasemmisto esittää", "vasemmisto") is True


def test_sna_edges_are_co_mentions_and_say_so():
    documents = [{"source_id": "a", "phase_2": "government and opposition disagreed"}]

    graph = build_social_network(documents, ["government", "opposition"])

    assert graph["edges"][0]["weight"] == 1
    assert "not a relationship" in graph["note"]


def test_controversy_needs_a_contrast_marker_not_just_a_co_mention():
    both = [{"source_id": "a", "phase_2": "government and opposition both appear"}]
    opposed = [{"source_id": "b", "phase_2": "the opposition is against the government"}]

    plain = analyse_controversies(both, ["government", "opposition"])
    marked = analyse_controversies(opposed, ["government", "opposition"])

    assert plain == []
    assert marked and marked[0]["terms"] == ["government", "opposition"]
    assert marked[0]["evidence"][0]["marker"] in {"against", "opposition"}


def test_rdf_gives_one_entity_one_iri_across_both_steps():
    documents = [
        {
            "source_id": "a",
            "project_id": "ai26",
            "phase_1": "Tekoäly mainitaan kuvassa.",
            "phase_2": "Tekoäly on nodal point.",
        }
    ]

    turtle = to_turtle(documents, signifiers=["tekoäly"])

    iri_lines = [
        line
        for line in turtle.splitlines()
        if line.startswith("https://tomitoivio.github.io/LaclauGPT/entity/")
    ]
    assert iri_lines, turtle
    assert turtle.count("lgp:mentions") == 2, "one mention from each step, one entity"
    assert turtle.count(" a lgp:Signifier") == 1
    assert "lgp:hasSocialSemiotics" in turtle and "lgp:hasDiscourseAnalysis" in turtle


def test_quoted_phrases_are_a_reading_aid_not_a_taxonomy():
    phrases = quoted_phrases('The nodal point is "tekoäly" and "kilpailukyky" matters.')

    assert phrases == ["tekoäly", "kilpailukyky"]


def test_the_switchboard_can_be_printed_without_a_model(capsys):
    from run import main

    assert main(["--config"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["phase_3"]["dna"] in {True, False}


def test_the_phases_flag_runs_only_what_it_names(tmp_path):
    """An operational run may be held to phases 1 and 2, and the run log must say so.

    Phase 3 is a group of optional methods, so leaving ``phase_3`` out of ``--phases`` switches all of
    them off for this invocation without editing the switchboard a researcher works from.
    """
    summary = run(
        ITEMS, analyze=fake_model, workdir=tmp_path, config=_phases_override("phase_1,phase_2")
    )

    assert summary["phases"] == {"phase_1": True, "phase_2": True, "phase_3": []}
    assert summary["ran"] == ["phase_1", "phase_2"]
    assert not (tmp_path / "phase_3").exists()


def test_the_phases_flag_keeps_the_declared_optional_methods_when_phase_3_is_named(tmp_path):
    summary = run(ITEMS, analyze=fake_model, workdir=tmp_path, config=_phases_override("phase_3"))

    assert summary["phases"]["phase_1"] is False and summary["phases"]["phase_2"] is False
    assert summary["phases"]["phase_3"] == sorted(
        method for method, on in CONFIG["phase_3"].items() if on
    )


def test_an_unknown_phase_name_is_refused_rather_than_ignored():
    """A typo in a scheduler line must fail loudly; a quietly ignored name changes what ran."""
    with pytest.raises(ValueError, match="unknown phase"):
        _phases_override("phase_1,phase_9")


def test_the_cli_refuses_an_unknown_phase_before_reading_items(tmp_path, capsys):
    from run import main

    items = tmp_path / "items.json"
    items.write_text("[]", encoding="utf-8")

    with pytest.raises(SystemExit) as exit_info:
        main(["--items", str(items), "--workdir", str(tmp_path), "--phases", "phase_4"])

    assert exit_info.value.code == 2
    assert "unknown phase" in capsys.readouterr().err
