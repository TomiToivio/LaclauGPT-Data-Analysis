"""#963: the core-only boundary audit inventory must match the tree (#380, #949).

docs/CORE_ONLY_BOUNDARY_AUDIT.md is the human audit of what the default analysis contains and
where each optional Phase 3 extension lives. An audit that silently omits the newest strategy is
worse than none, because it looks complete. This guard fails when an optional surface on disk is
not named in the audit.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs" / "CORE_ONLY_BOUNDARY_AUDIT.md"
DOCS_INDEX = ROOT / "docs" / "README.md"
STRATEGIES = ROOT / "analytical_strategies"
REGISTRY = ROOT / "src" / "laclaugpt_data_analysis" / "stages" / "registry.json"

#: Directories that are not optional strategies: the loader reads strategy dirs only.
NOT_STRATEGIES = {"__pycache__", "configs"}

EVIDENCE_TESTS = (
    "test_issue949_core_only_isolation.py",
    "test_issue949_optional_plugins.py",
    "test_issue359_core_runtime_isolation.py",
    "test_issue359_prompt_inventory_doc.py",
    "test_issue359_ep24_roundtrip.py",
    "test_issue359_ep24_pipeline_roundtrip.py",
    "test_issue359_ep24_envelope_through_core.py",
)


def optional_strategy_dirs() -> set[str]:
    return {
        path.name
        for path in STRATEGIES.iterdir()
        if path.is_dir() and path.name not in NOT_STRATEGIES
    }


def test_the_audit_document_exists_and_is_indexed() -> None:
    assert AUDIT.is_file(), "the #963 audit document is missing"
    assert "CORE_ONLY_BOUNDARY_AUDIT.md" in DOCS_INDEX.read_text(encoding="utf-8")


def test_every_optional_strategy_directory_is_named_in_the_audit() -> None:
    text = AUDIT.read_text(encoding="utf-8")
    missing = sorted(name for name in optional_strategy_dirs() if f"`{name}`" not in text)
    assert not missing, f"optional strategies missing from the audit inventory: {missing}"


def test_every_optional_registry_stage_is_named_in_the_audit() -> None:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    text = AUDIT.read_text(encoding="utf-8")
    missing = sorted(
        entry["id"] for entry in registry["phase_2_stages"] if f"`{entry['id']}`" not in text
    )
    assert not missing, f"optional registry stages missing from the audit: {missing}"


def test_every_canonical_stage_id_is_named_in_the_audit() -> None:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    text = AUDIT.read_text(encoding="utf-8")
    missing = sorted(
        entry["id"] for entry in registry["canonical_stages"] if f"`{entry['id']}`" not in text
    )
    assert not missing, f"canonical stages missing from the audit: {missing}"


def test_the_evidence_tests_the_audit_cites_exist() -> None:
    text = AUDIT.read_text(encoding="utf-8")
    for name in EVIDENCE_TESTS:
        assert name in text, f"the audit does not cite {name}"
        assert (ROOT / "tests" / name).is_file(), f"cited test is missing: {name}"
