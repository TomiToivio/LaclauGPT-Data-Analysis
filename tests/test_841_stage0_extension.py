"""Issue #841: the Stage 0 extensions — versioned policy file, CLI, dispatch preflight, adapters.

Synthetic data only. No model, no network, no database.
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from laclaugpt_data_analysis.stage0 import (
    NullClassifier,
    Stage0Config,
    check_dispatch,
    dump_config,
    enrich_with_spacy,
    load_config,
    spacy_available,
)

POLICY = """
project_id: ai26
mode: topic_or_entity
policy_version: stage0-test-1
language_allow: [fi, en]
language_block: [ru]
language_threshold: 0.5
allow_unknown_language: true
topic_threshold: 0.34
entity_fuzzy: false
fuzzy_threshold: 88.0
"""


def _write(tmp_path: Path, text: str, name: str = "policy.yaml") -> Path:
    path = tmp_path / name
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


def test_policy_file_round_trips_and_is_canonical(tmp_path):
    config = load_config(_write(tmp_path, POLICY))
    assert config.policy_version == "stage0-test-1"
    assert config.language_allow == ["fi", "en"]
    again = load_config(_write(tmp_path, dump_config(config), "again.yaml"))
    assert again == config


def test_a_typo_in_a_policy_is_an_error_not_a_default(tmp_path):
    with pytest.raises(ValueError):
        load_config(_write(tmp_path, POLICY + "\ntopic_treshold: 0.5\n", "typo.yaml"))


def test_missing_policy_file_field_uses_the_documented_default(tmp_path):
    config = load_config(_write(tmp_path, "project_id: ai26\npolicy_version: v1\n", "minimal.yaml"))
    assert config.mode == "topic_or_entity"
    assert config.language_threshold == 0.5


NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _record(**overrides):
    base = {
        "source_id": "r1",
        "published_at": (NOW - timedelta(hours=2)).isoformat(),
        "routing": "approved",
        "approved": True,
    }
    base.update(overrides)
    return base


def test_fresh_approved_record_may_start():
    verdict = check_dispatch(_record(), now=NOW)
    assert verdict.allowed and verdict.reason_codes == ()


def test_the_seven_day_boundary_is_inclusive_and_a_second_later_is_not():
    boundary = _record(published_at=(NOW - timedelta(hours=168)).isoformat())
    assert check_dispatch(boundary, now=NOW).allowed is True

    late = _record(published_at=(NOW - timedelta(hours=168, seconds=1)).isoformat())
    verdict = check_dispatch(late, now=NOW)
    assert not verdict.allowed and "stale_beyond_window" in verdict.reason_codes


def test_manual_approval_cannot_bypass_the_age_cutoff():
    old = _record(
        published_at=(NOW - timedelta(days=9)).isoformat(),
        approved=False,
        manual_decision="approved",
    )
    verdict = check_dispatch(old, now=NOW)
    assert not verdict.allowed and "stale_beyond_window" in verdict.reason_codes


def test_unapproved_and_held_records_do_not_start_and_say_which():
    assert (
        "not_approved_for_processing"
        in check_dispatch(_record(approved=False), now=NOW).reason_codes
    )
    held = _record(routing="hold", approved=False)
    assert "stage0_hold" in check_dispatch(held, now=NOW).reason_codes


def test_missing_and_future_publication_times_are_metadata_problems():
    assert (
        "publication_time_unknown" in check_dispatch(_record(published_at=""), now=NOW).reason_codes
    )
    future = _record(published_at=(NOW + timedelta(hours=3)).isoformat())
    assert "published_in_future" in check_dispatch(future, now=NOW).reason_codes


def test_security_blocks_regardless_of_approval():
    blocked = _record(security={"blocked": True})
    verdict = check_dispatch(blocked, now=NOW)
    assert not verdict.allowed and verdict.reason_codes[0] == "security_block"


def test_already_processed_records_are_not_dispatched_twice():
    seen = _record(stage1_started_at="2026-12-09T10:00:00+00:00")
    assert "already_processed" in check_dispatch(seen, now=NOW).reason_codes


def test_spacy_absence_degrades_instead_of_failing():
    status = spacy_available()
    enrichment = enrich_with_spacy("Tekoäly muuttaa työtä.", "fi")
    assert enrichment.status.available is False
    assert enrichment.entities == [] and enrichment.lemmas == []
    assert status.available in (True, False)  # never raises, whatever is installed


def test_null_classifier_is_the_explicit_baseline():
    assert NullClassifier().classify("x", language="fi", topics=["ai"]) == {}


def test_cli_end_to_end_adds_a_namespaced_block(tmp_path):
    records = tmp_path / "records.jsonl"
    records.write_text(
        "\n".join(
            [
                json.dumps({"source_id": "a", "text": "Hallitus säätelee tekoälyä."}),
                json.dumps({"source_id": "b", "text": ""}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "out.jsonl"
    config = _write(tmp_path, POLICY)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "laclaugpt_data_analysis.stage0",
            "--input",
            str(records),
            "--config",
            str(config),
            "--out",
            str(out),
            "--summary",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [line["source_id"] for line in lines] == ["a", "b"]
    assert all("stage_0" in line for line in lines)
    assert lines[0]["stage_0"]["policy_version"] == "stage0-test-1"
    assert "routing" in json.loads(result.stderr.strip().splitlines()[-1])


def test_cli_print_config_shows_the_versioned_policy(tmp_path):
    config = _write(tmp_path, POLICY)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "laclaugpt_data_analysis.stage0",
            "--input",
            str(config),
            "--config",
            str(config),
            "--print-config",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "policy_version: stage0-test-1" in result.stdout


def test_config_defaults_are_conservative():
    config = Stage0Config()
    assert config.mode == "topic_or_entity"
    assert config.entity_fuzzy is False, "fuzzy matching must be opted into, never assumed"


def test_cli_uses_approved_registry(tmp_path):
    from laclaugpt_data_analysis.stage0.cli import main

    records = tmp_path / "input.jsonl"
    records.write_text(json.dumps({"source_id": "a", "text": "Testville"}) + "\n")
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps([{"canonical_id": "place:test", "label": "Testville"}]))
    out = tmp_path / "out.jsonl"
    assert main(["--input", str(records), "--registry", str(registry), "--out", str(out)]) == 0
    mentions = json.loads(out.read_text())["stage_0"]["mentions"]
    assert mentions[0]["canonical_id"] == "place:test"
    assert mentions[0]["resolved"] is True


def test_cli_refuses_duplicate_registry_ids(tmp_path):
    from laclaugpt_data_analysis.stage0.cli import main

    records = tmp_path / "input.jsonl"
    records.write_text("{}\n")
    registry = tmp_path / "registry.json"
    row = {"canonical_id": "place:test", "label": "Testville"}
    registry.write_text(json.dumps([row, row]))
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(records), "--registry", str(registry)])
    assert exc.value.code == 2
