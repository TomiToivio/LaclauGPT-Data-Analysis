"""Guard the recorded code and Markdown inventory against silent link rot (#1064)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs" / "CODE_AND_MARKDOWN_INVENTORY.md"

ROW = re.compile(r"^\| `([^`]+)` \| .+ \| \d+ \| (.+) \|$")
TRIAGE_PREFIXES = ("Keep", "Retain", "Candidate")


def test_inventory_rows_name_existing_files_and_known_triage() -> None:
    lines = INVENTORY.read_text(encoding="utf-8").splitlines()
    rows = [ROW.match(line) for line in lines]
    parsed = [row for row in rows if row is not None]
    assert len(parsed) >= 150, "the per-file triage table should cover docs/ plus the root files"

    missing = [match.group(1) for match in parsed if not (ROOT / match.group(1)).exists()]
    assert not missing, f"inventory names absent files: {missing}"

    unknown = [
        match.group(1)
        for match in parsed
        if not match.group(2).startswith(TRIAGE_PREFIXES)
    ]
    assert not unknown, f"inventory triage value is not Keep/Retain/Candidate: {unknown}"

    maintained = sorted(
        str(path.relative_to(ROOT)) for path in [*ROOT.glob("*.md"), *ROOT.glob("docs/**/*.md")]
    )
    listed = {match.group(1) for match in parsed}
    assert listed == set(maintained), (
        "inventory is out of sync with maintained docs: "
        f"missing {sorted(set(maintained) - listed)}, "
        f"extra {sorted(listed - set(maintained))}"
    )


def test_inventory_is_indexed_in_docs_readme() -> None:
    index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    assert "(CODE_AND_MARKDOWN_INVENTORY.md)" in index
