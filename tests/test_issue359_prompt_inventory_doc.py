"""`docs/CORE_PROMPTS_AND_ONTOLOGY.md` must not drift from the prompt tree (#359).

The documentation acceptance line asks for the exact versioned prompts to be documented. A prose table rots
the moment someone adds `v4`, so the document is treated as a **claim set** and this module checks it:

1. **No silent additions.** Every markdown file under `prompts/` must appear in the document. A new prompt
   that nobody documented fails here rather than living quietly in the package.
2. **No fabricated rows.** Every documented prompt id and version must resolve through `PromptLibrary.load`,
   and the resolved path must be the one the document writes — a typo in a version is caught as a lookup
   failure, not discovered by an operator whose stage suddenly cannot find its prompt.
3. **Authorities exist.** Every `src/` or `docs/` path the document names as an authority must exist.

What it deliberately cannot check: whether a stage *should* use the version it uses, whether a prompt's text
still matches the theory it cites, or whether a listed-but-unreferenced prompt is history or a defect. The
document says so; a guard that pretended otherwise would be the more dangerous artefact.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from laclaugpt_data_analysis.prompt_library import PromptLibrary

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "CORE_PROMPTS_AND_ONTOLOGY.md"
PROMPTS = ROOT / "src" / "laclaugpt_data_analysis" / "prompts"

TABLE_ROW = re.compile(r"\|\s*`([\w.]+)`\s*\|\s*`(v\d+)`\s*\|\s*`([^`]+\.md)`\s*\|")
LIST_ROW = re.compile(r"-\s*`([^`]+\.md)`\s*\(`([\w.]+)`\s*`(v\d+)`\)")
AUTHORITY = re.compile(r"`((?:src|docs|schemas|analysis)/[^`]+?\.(?:py|md|yaml|json))`")


def _document() -> str:
    assert DOC.is_file(), "docs/CORE_PROMPTS_AND_ONTOLOGY.md is missing"
    return DOC.read_text(encoding="utf-8")


def _documented_prompts(text: str) -> set[tuple[str, str, str]]:
    """(id, version, repository path) for every prompt row, in either table form."""
    found: set[tuple[str, str, str]] = set()
    for pid, version, path in TABLE_ROW.findall(text):
        found.add((pid, version, path))
    for path, pid, version in LIST_ROW.findall(text):
        found.add((pid, version, path))
    return found


def _prompt_files() -> set[str]:
    return {
        (PROMPTS / relative).relative_to(ROOT).as_posix()
        for relative in (p.relative_to(PROMPTS) for p in PROMPTS.rglob("*.md"))
        if relative.name != "README.md"
    }


def test_every_prompt_file_is_documented():
    undocumented = _prompt_files() - {path for _, _, path in _documented_prompts(_document())}
    assert not undocumented, "prompt files exist that the inventory does not list: " + ", ".join(
        sorted(undocumented)
    )


def test_no_documented_prompt_has_gone_missing():
    on_disk = _prompt_files()
    stale = {path for _, _, path in _documented_prompts(_document())} - on_disk
    assert not stale, "the inventory lists prompt files that no longer exist: " + ", ".join(
        sorted(stale)
    )


@pytest.mark.parametrize(
    ("pid", "version", "path"),
    sorted(_documented_prompts(DOC.read_text(encoding="utf-8")) if DOC.is_file() else set()),
)
def test_a_documented_prompt_id_and_version_resolves(pid: str, version: str, path: str):
    resource = PromptLibrary().load(pid, version=version)
    resolved = (PROMPTS / resource.path).relative_to(ROOT).as_posix()
    assert resolved == path, (
        f"documented {path} but the library resolves {pid}:{version} to {resolved}"
    )


def test_named_authorities_exist():
    missing = [p for p in AUTHORITY.findall(_document()) if not (ROOT / p).exists()]
    assert not missing, "the inventory names authorities that do not exist: " + ", ".join(
        sorted(set(missing))
    )


ENV_VAR = re.compile(r"`(LACLAUGPT_[A-Z0-9_]+)`")


def test_every_documented_configuration_variable_still_exists_in_src():
    """A renamed or removed switch must not linger in the document as a working option."""
    documented = set(ENV_VAR.findall(_document()))
    assert documented, (
        "the configuration section documents no variables; the guard would be vacuous"
    )
    source = " ".join(
        path.read_text(encoding="utf-8", errors="ignore") for path in (ROOT / "src").rglob("*.py")
    )
    missing = sorted(name for name in documented if name not in source)
    assert not missing, (
        "documented configuration variables no longer referenced in src: " + ", ".join(missing)
    )
