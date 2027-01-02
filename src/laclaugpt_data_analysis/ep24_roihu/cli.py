"""Command-line entry point of the EP24 Roihu reprocessing (#1049).

`main` parses the mode (preflight, smoke, pilot, full, resume), runs the preflight, selects
the rows, runs `process` for each selected row, exports the tables and writes the
validation report; `python -m laclaugpt_data_analysis.ep24_roihu` reaches it through
`__main__.py`.
"""

from __future__ import annotations

import argparse
import json
import os

from ..ep24_phase2 import PHASE2_PROMPT_VERSION
from ..roihu_common import sha256_text, stable_json
from .constants import (
    DEFAULT_MODEL,
    DEFAULT_PRIVATE_ROOT,
    PREANALYSIS_PROMPT_VERSION,
    PROMPT_VERSION,
)
from .export import export
from .rows import load_rows, select_rows
from .runner import process
from .state import EP24State
from .validation import preflight, write_validation_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=("preflight", "smoke", "pilot", "full", "resume"),
        nargs="?",
        default="pilot",
    )
    parser.add_argument(
        "--private-root",
        default=os.getenv("LACLAUGPT_EP24_PRIVATE_ROOT", str(DEFAULT_PRIVATE_ROOT)),
    )
    parser.add_argument("--model", default=os.getenv("EP24_ANALYSIS_MODEL", DEFAULT_MODEL))
    args = parser.parse_args(argv)

    paths, entries, book_hash, config, report = preflight(args.private_root, args.model)
    if args.mode == "preflight":
        print(json.dumps(report, indent=2))
        return 0

    state = EP24State(paths["db"])
    selected = select_rows(
        load_rows(paths["finland"]),
        load_rows(paths["poland"]),
        args.mode,
        int(config.get("pilot_size", 20)),
    )
    config_hash = sha256_text(stable_json(config))
    state.metadata(
        "run",
        {
            "mode": args.mode,
            "model": args.model,
            "prompt": PROMPT_VERSION,
            "preanalysis_prompt": PREANALYSIS_PROMPT_VERSION,
            "phase2_prompt": PHASE2_PROMPT_VERSION,
            "codebook": book_hash,
            "config": config_hash,
            "record_count": len(selected),
        },
    )
    for country, row in selected:
        process(
            country,
            row,
            paths["finland"] if country == "FI" else paths["poland"],
            state,
            entries,
            args.model,
            book_hash,
            config_hash,
            config,
            paths,
        )
    phase2_fingerprint = sha256_text(
        stable_json(
            {
                "model": args.model,
                "codebook": book_hash,
                "config": config_hash,
                "phase2_prompt": PHASE2_PROMPT_VERSION,
            }
        )
    )
    outputs = export(state, paths, phase2_fingerprint=phase2_fingerprint)
    validation = write_validation_report(
        paths=paths,
        state=state,
        mode=args.mode,
        model=args.model,
        selected=selected,
        outputs=outputs,
    )
    print(
        json.dumps(
            {**report, "mode": args.mode, "outputs": outputs, "report": str(validation)}, indent=2
        )
    )
    return 0
