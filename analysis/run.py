"""Run the whole analysis: phase 1, phase 2, and whichever optional phase-3 methods are switched on.

This file is the switchboard, and it is meant to be the first file a reader opens. The order is the
order of the work:

    source text/media → phase 1 (social semiotics) → phase 2 (discourse analysis) → optional methods

Everything is configured in one plain dictionary. Turning a phase-3 method on or off is editing a
`True` to a `False` here, nothing else:

    CONFIG = {
        "phase_1": True,
        "phase_2": True,
        "phase_3": {"dna": False, "sna": False, "controversy": False, "rdf": False},
        "signifiers": ["tekoäly", "kilpailukyky"],   # the words DNA tracks
        "actors": ["Orpo", "Marin"],                 # the people SNA tracks
    }

Two things are deliberately absent. There is no plugin system and no registry: a method is a function
in `phase_3/`, called in one line below. And there is no automatic vocabulary: `signifiers` and `actors`
are declared by the researcher, because deciding what counts as a signifier is a research decision,
not a default.

Usage from Python:

    from analysis.run import CONFIG, run
    summary = run(items, analyze=my_model, workdir=Path("data/analysis"))

Usage from the command line, when a model is configured in the environment:

    python analysis/run.py --items items.json --workdir data/analysis
    python analysis/run.py --config          # show what would run, and with which methods on
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

REPO = Path(__file__).resolve().parents[1]
for _directory in (
    REPO,
    REPO / "analysis",
    REPO / "analysis" / "phase_1",
    REPO / "analysis" / "phase_2",
):
    if str(_directory) not in sys.path:
        sys.path.insert(0, str(_directory))

#: `analyze(prompt, content) -> str`. Injected, so this file knows no provider, endpoint or credential.
Analyze = Callable[[str, str], str]

#: The switchboard. Edit this dictionary; do not edit the code below it.
CONFIG: dict = {
    "phase_1": True,
    "phase_2": True,
    "structured_core": False,
    "phase_3": {
        "dna": False,
        "sna": False,
        "controversy": False,
        "rdf": False,
    },
    # Declared vocabulary. Empty lists produce empty graphs rather than guesses.
    "signifiers": [],
    "actors": [],
}


def _source_item_kwargs(item: dict) -> dict:
    """Return one record shaped for ``SourceItem``.

    A corpus record may carry ``title: null``. Measured on the NooPunk Qwen Cloud run of
    2026-12-08: pydantic raised ``string_type`` for ``SourceItem.title`` and the whole batch
    aborted before a single item was analysed. ``SourceItem`` declares ``title`` as a string,
    so a sparse record is normalised here instead of dropping the item or the run.
    """
    kwargs = dict(item)
    if kwargs.get("title") is None:
        kwargs["title"] = ""
    return kwargs


def _phase_1(
    items: list[dict], analyze: Analyze, workdir: Path, structured: bool = False
) -> tuple[list[dict], list[str]]:
    """Run phase 1 for every item; return the per-item results and the failures."""
    from social_semiotics import Phase1Store, SourceItem, run_phase_1

    store = Phase1Store(workdir / "phase_1.sqlite3")
    results: list[dict] = []
    failures: list[str] = []
    for item in items:
        prepared = SourceItem(**_source_item_kwargs(item))
        if structured:
            from analysis.core_output import bind_checkpoint

            try:
                bind_checkpoint(store.path, "multimodality", prepared.model_dump())
            except (OSError, ValueError):
                failures.append(
                    "multimodality: unreadable or incompatible evidence, verify inputs and use a fresh workdir"
                )
                continue
        result = run_phase_1(prepared, store, analyze=analyze, structured=structured)
        results.append(
            {
                "source_id": prepared.source_id,
                "project_id": prepared.project_id,
                "text": item.get("text", ""),
                "phase_1": result.analysis,
                "phase_1_structured": (
                    result.step("social_semiotics").output.get("structured")
                    if structured and result.step("social_semiotics")
                    else None
                ),
                "modes": result.modes,
                "failed": [step.step for step in result.failed],
            }
        )
        failures += [f"phase 1 {prepared.source_id}: {step.error}" for step in result.failed]
    return results, failures


def _phase_2(
    documents: list[dict], analyze: Analyze, workdir: Path, structured: bool = False
) -> tuple[list[dict], list[str]]:
    """Run phase 2 over what phase 1 wrote; return the documents with their discourse analysis."""
    from discourse_analysis import DiscourseStore, Phase1Handoff, run_phase_2

    store = DiscourseStore(workdir / "phase_2.sqlite3")
    failures: list[str] = []
    for document in documents:
        if not document["phase_1"]:
            # Phase 2 reads a phase-1 description. Without one there is nothing to interpret, and
            # sending an empty string to a model would produce confident nonsense.
            document["phase_2"] = ""
            failures.append(f"phase 2 {document['source_id']}: no phase-1 analysis to read")
            continue
        handoff = Phase1Handoff(
            source_id=document["source_id"],
            project_id=document["project_id"],
            social_semiotics=(
                document["phase_1"]
                + "\n\nSTRUCTURED PHASE 1:\n"
                + json.dumps(document["phase_1_structured"], ensure_ascii=False)
                if structured and document.get("phase_1_structured") is not None
                else document["phase_1"]
            ),
            text=document["text"],
            modes_available=[mode for mode, present in document["modes"].items() if present],
        )
        if structured:
            from analysis.core_output import bind_checkpoint

            try:
                bind_checkpoint(store.path, "discourse_theory", handoff.model_dump())
            except (OSError, ValueError):
                failures.append(
                    "discourse_theory: unreadable or incompatible evidence, verify inputs and use a fresh workdir"
                )
                continue
        step = run_phase_2(handoff, store, analyze=analyze, structured=structured)
        document["phase_2"] = str(step.output.get("analysis", ""))
        if step.status is not None and str(step.status) == "failed":
            failures.append(f"phase 2 {document['source_id']}: {step.error}")
    return documents, failures


def run(
    items: list[dict],
    *,
    analyze: Analyze,
    workdir: Path,
    config: dict | None = None,
) -> dict:
    """Run the configured phases and write the optional artefacts under ``workdir/phase_3``.

    Returns a small summary — what ran, what failed, where the artefacts are — so a caller can print
    it or store it without reading the files back.
    """
    settings = {**CONFIG, **(config or {})}
    workdir = Path(workdir)
    structured = bool(settings.get("structured_core"))
    if structured:
        from analysis.core_output import VERSION

        if not settings["phase_1"] or not settings["phase_2"]:
            raise ValueError("structured core requires both phases")

        # Keep new prompt checkpoints separate from existing prose runs.
        workdir = workdir / VERSION
        settings["phase_3"] = {}
    workdir.mkdir(parents=True, exist_ok=True)
    # The effective switchboard, not the module default: a reader of the run log must be able to see
    # that phase 3 was off without opening the work directory or the calling shell.
    summary: dict = {
        "workdir": str(workdir),
        "ran": [],
        "failures": [],
        "phases": {
            "phase_1": bool(settings["phase_1"]),
            "phase_2": bool(settings["phase_2"]),
            "phase_3": sorted(method for method, on in settings["phase_3"].items() if on),
        },
    }

    documents = [
        {
            "source_id": item["source_id"],
            "project_id": item["project_id"],
            "text": item.get("text", ""),
        }
        for item in items
    ]

    if settings["phase_1"]:
        documents, failures = _phase_1(items, analyze, workdir, structured)
        summary["ran"].append("phase_1")
        summary["failures"] += failures

    if settings["phase_2"]:
        documents, failures = _phase_2(documents, analyze, workdir, structured)
        summary["ran"].append("phase_2")
        summary["failures"] += failures

    readable = [
        document for document in documents if document.get("phase_1") or document.get("phase_2")
    ]
    summary["documents"] = len(readable)
    if summary["phases"]["phase_3"]:
        _optional(readable, settings, workdir / "phase_3", summary)
    return summary


def _optional(readable, settings, output, summary):
    """Keep optional errors separate from core failures and isolate inputs per method."""
    from copy import deepcopy

    for name in ("dna", "sna", "controversy", "rdf", "quoted_phrases"):
        if name != "quoted_phrases" and not settings["phase_3"].get(name):
            continue
        try:
            docs = deepcopy(readable)
            signs = list(settings.get("signifiers") or [])
            actors = list(settings.get("actors") or [])
            output.mkdir(parents=True, exist_ok=True)
            if name == "dna":
                from phase_3 import build_discourse_network

                _write(output / "dna.json", build_discourse_network(docs, signs))
            elif name == "sna":
                from phase_3 import build_social_network

                _write(output / "sna.json", build_social_network(docs, actors))
            elif name == "controversy":
                from phase_3 import analyse_controversies

                _write(output / "controversy.json", analyse_controversies(docs, signs))
            elif name == "rdf":
                from phase_3 import to_turtle

                graph = to_turtle(docs, signifiers=signs, actors=actors)
                (output / "graph.ttl").write_text(graph, encoding="utf-8")
            else:
                from phase_3.common import quoted_phrases

                phrases = sorted({p for d in docs for p in quoted_phrases(d.get("phase_2", ""))})
                if phrases:
                    _write(output / "quoted_phrases.json", phrases)
                    summary["quoted_phrases"] = len(phrases)
                continue
            summary["ran"].append(f"phase_3.{name}")
        except Exception as exc:
            # Do not expose source content from an exception in operational logs.
            summary.setdefault("optional_failures", {})[name] = type(exc).__name__


def _write(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _phases_override(names: str) -> dict:
    """Turn ``--phases`` into the ``config`` override that ``run`` already accepts.

    Only the named phases run. Phase 3 is a group of optional methods, so naming it keeps the
    switchboard's per-method choices while leaving it out switches every method off. An unknown
    name is refused rather than ignored: a typo must not silently change what the run does.
    """
    wanted = {name.strip() for name in names.split(",") if name.strip()}
    unknown = wanted - {"phase_1", "phase_2", "phase_3"}
    if unknown:
        raise ValueError(f"unknown phase(s): {', '.join(sorted(unknown))}")
    return {
        "phase_1": "phase_1" in wanted,
        "phase_2": "phase_2" in wanted,
        "phase_3": {
            method: ("phase_3" in wanted and on) for method, on in CONFIG["phase_3"].items()
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--items", type=Path, help="JSON list of source items (source_id, project_id, text, ...)"
    )
    parser.add_argument("--workdir", type=Path, default=Path("data/analysis"))
    parser.add_argument("--config", action="store_true", help="print the switchboard and exit")
    parser.add_argument(
        "--phases",
        help=(
            "comma-separated phases to run in this invocation, e.g. phase_1,phase_2. "
            "A phase left out is switched off for this run only; the switchboard above "
            "stays the researcher's default. Naming phase_3 keeps the optional methods "
            "this switchboard declares for it."
        ),
    )
    parser.add_argument(
        "--structured-core",
        action="store_true",
        help="Use the minimal December JSON contract; phase 3 off",
    )
    parser.add_argument(
        "--strategy",
        choices=tuple(CONFIG["phase_3"]),
        action="append",
        help="Enable an optional strategy. Repeat for multiple strategies.",
    )
    args = parser.parse_args(argv)

    if args.config:
        print(json.dumps(CONFIG, indent=2, ensure_ascii=False))
        return 0

    if not args.items:
        parser.error("--items is required unless --config is used")

    override = None
    if args.phases:
        try:
            override = _phases_override(args.phases)
        except ValueError as error:
            parser.error(str(error))

    if args.strategy:
        if args.structured_core or (args.phases and "phase_3" not in args.phases.split(",")):
            parser.error("--strategy requires phase_3 and is incompatible with --structured-core")
        override = {**(override or {}), "phase_3": {key: True for key in args.strategy}}

    if args.structured_core:
        override = {**(override or {}), "structured_core": True}

    from social_semiotics.inference import endpoint_analyze_from_env, endpoint_identity_from_env

    identity = endpoint_identity_from_env()
    analyze = endpoint_analyze_from_env(identity=identity)
    items = json.loads(args.items.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        parser.error("--items must contain a JSON list")

    summary = run(items, analyze=analyze, workdir=args.workdir, config=override)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if summary["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
