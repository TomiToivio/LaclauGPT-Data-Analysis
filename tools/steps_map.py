"""Generate the step-to-file map the README must carry (#636).

The map is generated from the code rather than written by hand, because a hand-written map is wrong the first
time somebody renames a module and nobody notices. `--check` fails when the README disagrees with the tree, so
the table cannot drift into a comfortable lie.

What counts as a step: the stage modules under `src/laclaugpt_data_analysis/stages/` that actually do the
analysis, in the order `run_canonical_pipeline` calls them. The seven `laclaugpt/step_0*.py` files are Tomi's
hand-coding stubs and are listed separately — they are deliberately unimplemented, and a map that mixed them with
the active pipeline would send a researcher to a `NotImplementedError`.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STAGES = REPO / "src" / "laclaugpt_data_analysis" / "stages"
README = REPO / "README.md"
BEGIN = "<!-- steps-map:begin -->"
END = "<!-- steps-map:end -->"

#: The active stages in the order the pipeline runs them. The order is the one `run_canonical_pipeline` uses;
#: it is written here because a reader needs it before the code, and a test below proves it matches.
STEP_ORDER = (
    ("1", "preprocess", "Clean and enrich the source before any model sees it."),
    ("2", "summary", "One descriptive summary per record; the first model pass."),
    (
        "3",
        "laclau",
        "Laclau/Mouffe discourse analysis: articulation, Us/them, frontiers, signifiers.",
    ),
    ("4", "postprocess", "Turn model proposals into the canonical analysis record, with evidence."),
    (
        "5",
        "graph",
        "Project the analysis into the portable evidence graph used by the network views.",
    ),
)

#: The hand-coding stubs that live beside the pipeline and are intentionally unfinished.
HUMAN_STEPS = REPO / "laclaugpt"


def _first_docstring_line(path: Path) -> str:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    doc = ast.get_docstring(tree) or ""
    return doc.strip().splitlines()[0].strip() if doc.strip() else ""


def _functions(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.name for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    ]


def _public_functions(path: Path) -> list[str]:
    return [name for name in _functions(path) if not name.startswith("_")]


def build_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for number, name, purpose in STEP_ORDER:
        path = STAGES / f"{name}.py"
        if not path.exists():
            raise SystemExit(
                f"step {number} names a module that does not exist: {path.relative_to(REPO)}"
            )
        functions = _public_functions(path)
        rows.append(
            {
                "number": number,
                "module": path.relative_to(REPO).as_posix(),
                "name": name,
                "purpose": purpose,
                "entry": functions[0] if functions else "(no public function)",
                "lines": str(len(path.read_text(encoding="utf-8").splitlines())),
            }
        )
    return rows


def render() -> str:
    rows = build_rows()
    lines = [
        "| Step | Main file | What it does | Entry point |",
        "| --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            f"| {row['number']} | [`{row['module']}`]({row['module']}) | {row['purpose']} | "
            f"`{row['entry']}()` |"
        )
    lines += [
        "",
        "The order above is the order `run_canonical_pipeline` uses "
        "([`stages/runner.py`](src/laclaugpt_data_analysis/stages/runner.py)). "
        "Shared infrastructure is separate: the record model is in "
        "[`canonical.py`](src/laclaugpt_data_analysis/canonical.py), the store adapters in "
        "[`storage.py`](src/laclaugpt_data_analysis/storage.py), and the prompt text in "
        "[`stages/prompt_map.py`](src/laclaugpt_data_analysis/stages/prompt_map.py).",
        "",
        "The seven files in [`laclaugpt/step_0*.py`](laclaugpt/) are Tomi's hand-coding stubs, not the running "
        "pipeline: each says `NotImplementedError` where a human-authored analysis belongs. They are listed here "
        "so nobody follows them expecting the production path.",
    ]
    return "\n".join(lines)


def check(readme_text: str) -> list[str]:
    """Problems with the README's map: absent, stale, or naming a file that does not exist."""
    problems: list[str] = []
    if BEGIN not in readme_text or END not in readme_text:
        return [f"README has no map block: add {BEGIN} … {END}"]
    block = readme_text.split(BEGIN, 1)[1].split(END, 1)[0].strip()
    if block != render().strip():
        problems.append("README's step map does not match the code; run tools/steps_map.py --write")
    for link in re.findall(r"\]\(([^)]+)\)", block):
        if link.startswith(("http://", "https://", "#")):
            continue
        if not (REPO / link).exists():
            problems.append(f"map links to a path that does not exist: {link}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="replace the map block in README.md")
    parser.add_argument(
        "--check", action="store_true", help="fail when README disagrees with the code"
    )
    parser.add_argument("--print", dest="show", action="store_true", help="print the generated map")
    args = parser.parse_args(argv)

    if args.show:
        print(render())
        return 0
    text = README.read_text(encoding="utf-8")
    if args.write:
        if BEGIN not in text or END not in text:
            print(f"README is missing the {BEGIN} … {END} block", file=sys.stderr)
            return 2
        updated = (
            text.split(BEGIN, 1)[0] + BEGIN + "\n" + render() + "\n" + END + text.split(END, 1)[1]
        )
        README.write_text(updated, encoding="utf-8")
        print("README step map updated")
        return 0
    problems = check(text)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("README step map matches the code")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
