"""A runnable walkthrough of phases 1–3 on invented records (issue #1001).

Purpose
-------
A researcher can run this file without a model, a database or a credential and see
the same control flow the real pipeline uses: one record in, phase 1 (social
semiotics), phase 2 (Laclau/Mouffe discourse analysis), and one optional phase-3
method out. Everything is synthetic — the "model" below is a stub function with a
fixed answer — so the expected output is stable and checkable.

What it shows
-------------
1. A complete record travels through every step and its analysis is stored.
2. A record with a missing title is normalised, not dropped.
3. An empty corpus is a legal input: the run completes with zero documents instead
   of failing.

Run it
------
    python examples/synthetic_walkthrough/run_walkthrough.py --workdir /tmp/ai26-walkthrough

The workdir holds ``phase_1.sqlite3``, ``phase_2.sqlite3`` and
``phase_3/dna.json``; open the first two with any SQLite viewer to read the steps.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _directory in (
    REPO,
    REPO / "analysis",
    REPO / "analysis" / "phase_1",
    REPO / "analysis" / "phase_2",
):
    if str(_directory) not in sys.path:
        sys.path.insert(0, str(_directory))

from analysis.run import run  # noqa: E402  (path setup must happen first)

#: A deterministic stand-in for a text model. A real deployment injects an
#: OpenAI-compatible callable here (``analysis.run`` never reads a provider).
STUB_ANALYSIS = (
    "The synthetic source presents artificial intelligence as a neutral instrument of public-service "
    "modernisation. Efficiency is named as the shared value; questions about labour, accountability and "
    "who is excluded are left outside the represented field. Actors are the city and its residents, and "
    "the demand is a faster service rather than a different one. This paragraph is a fixed stub written "
    "for the walkthrough, not an analysis of any real text."
)

ITEMS = [
    {
        "source_id": "synthetic-complete",
        "project_id": "walkthrough",
        "title": "City announces an AI strategy",
        "text": "The city announces a new artificial-intelligence strategy for public services.",
        "language": "en",
    },
    {
        # A real corpus record may carry title: null; run.py normalises it.
        "source_id": "synthetic-missing-title",
        "project_id": "walkthrough",
        "title": None,
        "text": "Residents ask who is accountable for automated decisions about benefits.",
        "language": "en",
    },
]

CONFIG_OVERRIDE = {
    "phase_1": True,
    "phase_2": True,
    "phase_3": {"dna": True, "sna": False, "controversy": False, "rdf": False},
    # Declared vocabulary: an empty list would produce an empty graph, not a guess.
    "signifiers": ["artificial intelligence", "efficiency"],
    "actors": ["the city", "residents"],
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workdir", type=Path, default=Path("examples/synthetic_walkthrough/workdir")
    )
    parser.add_argument("--json", action="store_true", help="print the run summary as JSON")
    args = parser.parse_args(argv)

    workdir = args.workdir
    workdir.mkdir(parents=True, exist_ok=True)
    summary = run(
        ITEMS,
        analyze=lambda prompt, content: STUB_ANALYSIS,
        workdir=workdir,
        config=CONFIG_OVERRIDE,
    )

    artefacts = sorted(
        str(path.relative_to(workdir)) for path in workdir.rglob("*") if path.is_file()
    )
    print(f"workdir: {workdir}")
    print(f"phases: {', '.join(summary['ran'])}")
    print(f"records reaching an analysis: {summary['documents']}/{len(ITEMS)}")
    print(f"artefacts: {', '.join(artefacts)}")
    for failure in summary.get("failures", []):
        print(f"recorded failure: {failure}")
    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))

    # The walkthrough is a test as well as a demo: a silent regression is a failure.
    expected = {"phase_1.sqlite3", "phase_2.sqlite3", "phase_3/dna.json"}
    missing = expected - set(artefacts)
    if missing:
        print(f"ERROR: missing artefacts: {sorted(missing)}", file=sys.stderr)
        return 1
    if summary["documents"] != len(ITEMS):
        print(
            f"ERROR: expected {len(ITEMS)} records analysed, got {summary['documents']}",
            file=sys.stderr,
        )
        return 1
    if summary.get("failures"):
        print(f"ERROR: the stub run must not fail: {summary['failures']}", file=sys.stderr)
        return 1

    # Empty input is a legal corpus state: nothing to analyse is not an error.
    empty_workdir = workdir / "empty-corpus"
    empty_workdir.mkdir(parents=True, exist_ok=True)
    empty = run(
        [],
        analyze=lambda prompt, content: STUB_ANALYSIS,
        workdir=empty_workdir,
        config=CONFIG_OVERRIDE,
    )
    print(f"empty corpus: documents={empty['documents']} failures={empty.get('failures', [])}")
    if empty["documents"] != 0 or empty.get("failures"):
        print("ERROR: an empty corpus must run cleanly with zero documents", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
