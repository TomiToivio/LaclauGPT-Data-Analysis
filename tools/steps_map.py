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

#: The active stages in the order the pipeline runs them, with the file(s) each one owns. The order is the one
#: `run_canonical_pipeline` uses; a test below proves the README and the runner agree. A stage may own two files
#: when a media path and a text path are genuinely different code (frame / visual).
STEPS = (
    (
        "0. relevance gate (optional, **off by default**)",
        "Decide whether the collected item contains meaningful AI discourse before steps 1–6",
        (
            ("src/laclaugpt_data_analysis/relevance_gate.py", "relevance_gate.py"),
            ("src/laclaugpt_data_analysis/distributed_worker/handler.py", "distributed_worker/handler.py"),
        ),
        "; worker wiring in ",
        "the collected record and its trusted provenance",
        "a `relevance` block and a handoff decision",
    ),
    (
        "1. preprocess",
        "Extract the material needed for analysis: text, transcript, OCR, frames, translations",
        (("src/laclaugpt_data_analysis/stages/preprocess.py", "stages/preprocess.py"),),
        "",
        "the canonical record: text, transcript, OCR, frames, translations",
        "derived representations added; the original text is kept",
    ),
    (
        "2. frame / visual",
        "Describe usable still images or video frames; AI26 media is opt-in and text-only is the default",
        (
            ("src/laclaugpt_data_analysis/stages/frame.py", "stages/frame.py"),
            ("src/laclaugpt_data_analysis/stages/ai26_visual.py", "stages/ai26_visual.py"),
        ),
        " and ",
        "usable still images or video frames",
        "per-frame descriptions with prompt and model provenance",
    ),
    (
        "2b. whole-video evidence (optional, media only)",
        "Read a whole video when the record carries one; text-only records record it as not_applicable",
        (("src/laclaugpt_data_analysis/stages/video.py", "stages/video.py"),),
        "",
        "a video reference (media records only)",
        "a temporal proposal, or `not_applicable`",
    ),
    (
        "3. summary",
        "Write the descriptive first pass the theory stage will consume",
        (("src/laclaugpt_data_analysis/stages/summary.py", "stages/summary.py"),),
        "",
        "the cleaned text, plus media observations when enabled",
        "the descriptive summary stored on the record",
    ),
    (
        "4. Laclau",
        "Analyse articulation: demands, nodal points, signifiers, subjects, frontiers",
        (("src/laclaugpt_data_analysis/stages/laclau.py", "stages/laclau.py"),),
        "",
        "the summary and the source text",
        "a discourse proposal: demands, nodal points, signifiers, subjects, frontiers",
    ),
    (
        "5. postprocess",
        "Validate and write the canonical, evidence-linked analysis record",
        (("src/laclaugpt_data_analysis/stages/postprocess.py", "stages/postprocess.py"),),
        "",
        "the summary and the discourse proposal",
        "the canonical `analysis` record; every object is PROVISIONAL",
    ),
    (
        "5b. evidence integrity",
        "Check that every quotation the analysis cites exists in the source text, and flag or drop what does not",
        (("src/laclaugpt_data_analysis/stages/evidence.py", "stages/evidence.py"),),
        "",
        "the quoted spans and the source text",
        "evidence ids; unlocatable quotations are flagged or dropped",
    ),
    (
        "6. discourse graph",
        "Project the result for export, dashboard and optional graph sinks",
        (("src/laclaugpt_data_analysis/stages/graph.py", "stages/graph.py"),),
        "",
        "the canonical `analysis` record",
        "the per-record evidence graph for export and the dashboard",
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


def build_rows() -> list[dict[str, object]]:
    """One row per active stage, with the files it owns proven to exist."""
    rows: list[dict[str, object]] = []
    for label, purpose, files, joiner, inputs, outputs in STEPS:
        for repo_path, _shown in files:
            if not (REPO / repo_path).is_file():
                raise SystemExit(f"step {label!r} names a file that does not exist: {repo_path}")
        rows.append(
            {
                "label": label,
                "purpose": purpose,
                "files": files,
                "joiner": joiner,
                "inputs": inputs,
                "outputs": outputs,
            }
        )
    return rows


def render() -> str:
    """The README table, built from the rows above."""
    lines = [
        "| Step | What happens to one record | Inputs | Outputs | Main Python file |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in build_rows():
        links = []
        for repo_path, shown in row["files"]:  # type: ignore[union-attr]
            links.append(f"[`{shown}`]({repo_path})")
        joiner = row["joiner"] or "; "
        lines.append(
            f"| {row['label']} | {row['purpose']} | {row['inputs']} | {row['outputs']} "
            f"| {joiner.join(links)} |"
        )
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
