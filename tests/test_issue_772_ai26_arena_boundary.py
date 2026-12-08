"""Boundary tests for the AI26 arena metadata and public projection (#772)."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from laclaugpt_data_analysis.ai26_arena_boundary import (
    analysis_decision,
    arena_ids,
    has_evidenced_overlap,
    privacy_reason,
    public_projection,
    public_role_evidence,
    source_reference,
)
from laclaugpt_data_analysis.codebooks import load_codebook
from laclaugpt_data_analysis.exporters import write_public_projection_jsonl

ROOT = Path(__file__).resolve().parents[1]


def test_legacy_scalar_arena_is_preserved_and_normalised() -> None:
    record = {"arena": "elite", "source_url": "https://example.test/p/1"}

    assert arena_ids(record) == ("elites",)
    # Reading metadata never rewrites the stored scalar.
    assert record["arena"] == "elite"


def test_evidenced_overlap_is_allowed_without_losing_the_scalar() -> None:
    record = {
        "arena": "elites",
        "arenas": ["elites", "parliamentary"],
        "source_url": "https://example.test/p/2",
    }

    assert arena_ids(record) == ("elites", "parliamentary")
    assert has_evidenced_overlap(record) is True
    assert record["arena"] == "elites"


def test_missing_and_unknown_roles_fail_closed() -> None:
    assert arena_ids({"arena": ""}) == ("unknown",)
    assert arena_ids({"arena": "not-a-real-arena"}) == ("unknown",)
    assert arena_ids({}) == ("unknown",)
    assert privacy_reason({"arena": "unknown"}) == "unknown_role"
    assert privacy_reason({}) == "unknown_role"


def test_grassroots_requires_explicit_public_role_evidence() -> None:
    ordinary = {
        "arena": "grassroots",
        "public_identity": "public_role_only",
        "source_url": "https://example.test/ordinary/1",
        "source": {"author": "ordinary_person", "author_fullname": "Ordinary Person"},
        "content": {"text": "A searchable quotation."},
    }
    assert public_role_evidence(ordinary) is False
    assert privacy_reason(ordinary) == "ordinary_or_unknown_role"

    official = {
        **ordinary,
        "role_evidence": ["party register entry"],
    }
    assert public_role_evidence(official) is True
    assert privacy_reason(official) is None


def test_restricted_public_projection_contains_no_searchable_identity() -> None:
    record = {
        "arena": "grassroots",
        "source_url": "https://example.test/ordinary/2",
        "source_native_ids": {"document_id": "native-2"},
        "source": {
            "author": "ordinary_person",
            "author_fullname": "Ordinary Person",
            "raw_metadata": {"handle": "ordinary_person"},
        },
        "content": {"text": "A searchable quotation."},
        "analysis": {"status": "complete", "summary": "A searchable summary."},
        "review": {"status": "PROVISIONAL"},
        "human_readable": {"markdown": "A searchable report."},
    }

    projection = public_projection(record)
    encoded = json.dumps(projection, ensure_ascii=False)

    assert projection["privacy"]["classification"] == "restricted"
    assert projection["privacy"]["source_url"] == "withheld"
    assert projection["privacy"]["quotations"] == "withheld"
    assert projection["record_ref"] == source_reference(record)
    assert projection["record_ref"].startswith("sha256:")
    assert projection["arenas"] == ["grassroots"]
    assert "ordinary/2" not in encoded
    assert "ordinary_person" not in encoded
    assert "Ordinary Person" not in encoded
    assert "searchable" not in encoded
    assert "source_url" not in projection
    assert "content" not in projection
    assert "human_readable" not in projection

    # The restricted record still carries canonical identity and evidence.
    assert record["source_url"] == "https://example.test/ordinary/2"
    assert record["content"]["text"] == "A searchable quotation."


def test_public_role_projection_retains_identity() -> None:
    record = {
        "arena": "elites",
        "public_identity": "public_role_only",
        "role_evidence": ["official biography"],
        "source_url": "https://example.test/public/1",
        "source": {"author": "public_person"},
        "content": {"text": "An attributable public statement."},
    }

    projection = public_projection(record)

    assert projection["privacy"]["classification"] == "public_role"
    assert projection["source_url"] == "https://example.test/public/1"
    assert projection["content"]["text"] == "An attributable public statement."


def test_shared_synthetic_cases() -> None:
    cases = json.loads(
        (ROOT / "tests/fixtures/ai26_arena_cases_v1.json").read_text(encoding="utf-8")
    )["cases"]

    for case in cases:
        declared = case["arenas"]
        record = {
            "arena": declared[0] if declared else "",
            "arenas": declared,
            "role": case["role"],
            "public_identity": case["public_identity"],
            "source_url": f"https://example.test/{case['id']}",
            "source": {"author": case["id"]},
            "content": {"text": f"text for {case['id']}"},
        }
        expected = tuple(declared) if declared else ("unknown",)
        assert arena_ids(record) == expected
        if case["public_identity"] == "public_role_only" and case["role"] == "public":
            assert privacy_reason(record) is None
        else:
            assert privacy_reason(record) is not None


def test_relevance_outcomes_are_not_collapsed() -> None:
    ordinary = {
        "arena": "grassroots",
        "role": "ordinary",
        "public_identity": "suppress_identifiers_and_identifying_quotes",
        "source_url": "https://example.test/ordinary/3",
        "source": {"author": "ordinary_person"},
        "content": {"text": "A searchable quotation."},
    }

    assert analysis_decision(ordinary, relevance="non_relevant")["action"] == "excluded"
    assert analysis_decision(ordinary, relevance="unknown")["action"] == "pending_review"
    assert (
        analysis_decision(ordinary, relevance="relevant", relevance_status="failed")["action"]
        == "pending_review"
    )

    relevant = analysis_decision(ordinary, relevance="relevant")
    assert relevant["action"] == "analyse_restricted"
    assert relevant["public_view"]["privacy"]["source_url"] == "withheld"
    assert "ordinary/3" not in json.dumps(relevant["public_view"], ensure_ascii=False)


def test_public_writer_refuses_to_copy_restricted_identity(tmp_path: Path) -> None:
    records = [
        {
            "arena": "grassroots",
            "role": "ordinary",
            "source_url": "https://example.test/ordinary/4",
            "source": {"author": "ordinary_person"},
            "content": {"text": "A searchable quotation."},
        },
        {
            "arena": "elites",
            "role": "public",
            "public_identity": "public_role_only",
            "source_url": "https://example.test/public/4",
            "content": {"text": "An attributable statement."},
        },
    ]
    path = tmp_path / "public.jsonl"

    assert write_public_projection_jsonl(records, path) == 2
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["privacy"]["classification"] == "restricted"
    assert lines[1]["privacy"]["classification"] == "public_role"
    assert "ordinary/4" not in path.read_text(encoding="utf-8")
    assert "public/4" in path.read_text(encoding="utf-8")


def test_ai26_configs_and_codebook_declare_the_shared_contract() -> None:
    project = yaml.safe_load((ROOT / "config/projects/ai26.yaml").read_text(encoding="utf-8"))
    phase1 = yaml.safe_load((ROOT / "config/phase1/ai26.yaml").read_text(encoding="utf-8"))
    contract = project["arena_contract"]

    assert contract["id"] == "ai26-arenas-v1"
    assert contract["canonical_ids"] == ["elites", "grassroots", "parliamentary"]
    assert contract["scalar_field"] == "arena"
    assert contract["overlap_field"] == "arenas"
    assert contract["legacy_aliases"] == {"elite": "elites"}
    assert phase1["arena_contract"]["id"] == "ai26-arenas-v1"

    codebook = load_codebook(ROOT / "codebooks/public/ai26_v2.yaml")
    sections = codebook.sections
    assert sections["arena_contract"]["id"] == "ai26-arenas-v1"
    assert sections["arena_contract"]["scalar_field"] == "arena"
    assert sections["privacy_boundary"]["restricted_arenas"] == ["grassroots", "unknown"]
    assert sections["privacy_boundary"]["unknown_role"] == "fail_closed"
