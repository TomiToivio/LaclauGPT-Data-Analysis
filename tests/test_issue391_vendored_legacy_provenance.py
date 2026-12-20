"""Pin the vendored legacy EP24 snapshot to its recorded provenance (#391).

The legacy pipeline in ``pipelines/ep24_legacy`` is a frozen snapshot of
``TomiToivio/LaclauGPT-Multimodal-Analysis`` (branch ``legacy``), vendored on 2026-10-28. Its
``PROVENANCE.json`` records a size and a sha256 for every file, but nothing checked that the files on disk
still match, and the record did not name a source repository or commit at all — so "preserve provenance"
rested on a file that could drift silently.

This test makes the pin executable:

* every recorded file must match its recorded size **and** sha256, in both trees it exists in
  (``src/`` is the import path the steps use; ``vendor/`` is the copy the harness prepends);
* the provenance record must name the source repository, a full 40-character commit, a sync policy and a
  licence, and its ``file_count`` must agree with the files it lists.

No network access: the hashes *are* the pin, so the archived upstream never has to be reachable for this to
run in CI.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

PIPELINE_ROOT = (
    Path(__file__).resolve().parents[1] / "src/laclaugpt_data_analysis/pipelines/ep24_legacy"
)
PROVENANCE = PIPELINE_ROOT / "PROVENANCE.json"
TREES = ("src", "vendor")


@pytest.fixture(scope="module")
def provenance() -> dict:
    return json.loads(PROVENANCE.read_text(encoding="utf-8"))


def test_provenance_names_its_source_and_pin(provenance):
    assert provenance["source_repository"] == "TomiToivio/LaclauGPT-Multimodal-Analysis"
    assert re.fullmatch(r"[0-9a-f]{40}", provenance["source_ref"]), (
        "source_ref must be a full commit SHA"
    )
    assert provenance["sync_policy"].strip(), "a frozen snapshot must say how re-import is allowed"
    assert "CC0" in provenance["license"], "the licence must be recorded, not implied"
    assert provenance["file_count"] == len(provenance["files"])


@pytest.mark.parametrize("tree", TREES)
def test_every_vendored_file_matches_its_recorded_digest(provenance, tree):
    checked = 0
    for name, meta in provenance["files"].items():
        path = PIPELINE_ROOT / tree / name
        assert path.is_file(), f"{tree}/{name} is recorded but missing"
        data = path.read_bytes()
        assert len(data) == meta["bytes"], f"{tree}/{name}: size drifted from the record"
        assert hashlib.sha256(data).hexdigest() == meta["sha256"], (
            f"{tree}/{name}: content drifted from the recorded legacy snapshot; "
            "re-import by pinning a new commit and recording the diff, never by editing in place"
        )
        checked += 1
    assert checked == len(provenance["files"])


def test_the_two_trees_are_the_same_snapshot(provenance):
    """src/ is imported, vendor/ is prepended by the harness — they must not diverge."""
    for name in provenance["files"]:
        src = (PIPELINE_ROOT / "src" / name).read_bytes()
        vendor = (PIPELINE_ROOT / "vendor" / name).read_bytes()
        assert src == vendor, f"{name} differs between src/ and vendor/"
