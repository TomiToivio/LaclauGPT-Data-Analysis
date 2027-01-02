"""Synthetic tests for the optional DNA strategy's corpus command."""

from datetime import UTC, datetime

import pytest
from analytical_strategies.discourse_network_analysis.discourse_network_analysis import (
    corpus_main,
    corpus_network,
)

from laclaugpt_data_analysis.discourse_network import DiscourseStatement, EvidenceSpan


def row(identifier, actor, concept, stance="support", day=1, **overrides):
    data = dict(
        statement_id=identifier,
        source_url=f"https://example.invalid/{identifier}",
        actor_id=actor,
        actor_name=actor,
        concept_id=concept,
        concept_label=concept,
        stance=stance,
        project_id="synthetic",
        validation_status="reviewed",
        timestamp=datetime(2026, 1, day, tzinfo=UTC),
        evidence=EvidenceSpan(quote="synthetic evidence"),
    )
    data.update(overrides)
    return DiscourseStatement(**data)


def test_stacked_actor_and_concept_projections():
    rows = [
        row("1", "a", "x"),
        row("2", "a", "x"),
        row("3", "b", "x"),
        row("4", "c", "x", "oppose"),
        row("5", "a", "y", "oppose"),
        row("6", "b", "y", "oppose"),
        row("7", "c", "y", "oppose"),
        row("8", "d", "x", "unknown"),
    ]
    report = corpus_network(rows, project_id="synthetic")
    assert report["coverage"]["included_statements"] == 7
    assert report["coverage"]["excluded"] == {"uncoded": 1}
    edges = {(e["source"], e["target"]): e["weight"] for e in report["actor_congruence"]}
    assert edges[("a", "b")] == 3
    conflicts = {(e["source"], e["target"]): e["weight"] for e in report["actor_conflict"]}
    assert conflicts[("a", "c")] == 2
    assert report["concept_congruence"][0]["weight"] == 1
    assert report["concept_conflict"][0]["weight"] == 3
    assert report == corpus_network(list(reversed(rows)), project_id="synthetic")


def test_review_and_scope():
    rows = [
        row("1", "a", "x"),
        row("2", "b", "x", validation_status="provisional"),
        row("3", "c", "x", validation_status="rejected"),
    ]
    assert corpus_network(rows, project_id="synthetic")["coverage"]["included_statements"] == 1
    assert (
        corpus_network(rows, project_id="synthetic", include_provisional=True)["coverage"][
            "included_statements"
        ]
        == 2
    )
    with pytest.raises(ValueError, match="explicit project"):
        corpus_network(rows, project_id="another")
    with pytest.raises(ValueError, match="duplicate"):
        corpus_network([rows[0], rows[0]], project_id="synthetic")


def test_half_open_window_and_undated():
    rows = [row("1", "a", "x"), row("2", "b", "x", day=2), row("3", "c", "x", timestamp=None)]
    report = corpus_network(
        rows,
        project_id="synthetic",
        start=datetime(2026, 1, 1, tzinfo=UTC),
        end=datetime(2026, 1, 2, tzinfo=UTC),
    )
    assert report["coverage"]["included_statements"] == 1
    assert report["coverage"]["excluded"] == {"outside_window": 1, "undated": 1}


def test_cli_windows(tmp_path, capsys):
    import json

    path = tmp_path / "statements.jsonl"
    path.write_text(
        "\n".join(s.model_dump_json() for s in [row("1", "a", "x"), row("2", "b", "x", day=2)]),
        encoding="utf-8",
    )
    assert (
        corpus_main(
            [
                "--input",
                str(path),
                "--project-id",
                "synthetic",
                "--start",
                "2026-01-01T00:00:00+00:00",
                "--end",
                "2026-01-03T00:00:00+00:00",
                "--window-days",
                "1",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert [w["coverage"]["included_statements"] for w in report["windows"]] == [1, 1]
