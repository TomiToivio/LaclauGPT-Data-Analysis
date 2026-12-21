#!/usr/bin/env python3
"""Report inter-coder agreement (human-human and human-model) from a codes CSV.

Backlog item from the long-term research-platform roadmap: coding runs need a
quick, dependency-free agreement report before results are trusted. This CLI
reads a codes CSV with ``unit,coder,label`` columns (an optional ``kind``
column with values ``human``/``model`` is respected when present) and reports,
as JSON:

* human-human agreement: pairwise Cohen's kappa inside the human coder group,
  plus one Krippendorff nominal alpha over all human coders; and
* human-model agreement: one pairwise kappa per (human, model) coder pair.

Human and model codes are never pooled into a single number: the report keeps
the two sides separate so a reviewer can see which side (or which coder)
drives disagreement. Missing labels are handled by the metrics -- a unit both
coders coded is required for a pairwise kappa, and alpha counts coincidences
only among the coders present on each unit.

Coder identity: when the CSV has a ``kind`` column it decides human vs model.
Otherwise every coder whose id contains the substring ``model`` is treated as a
model coder, and ``--model-coders`` (comma separated) overrides that heuristic
explicitly. All fixtures for this tool are synthetic.

Usage::

    python scripts/agreement_report.py --codes codes.csv
    python scripts/agreement_report.py --codes codes.csv --model-coders model-1

Exit codes: 0 ok, 2 usage error.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

# Run from a checkout without an editable install: the repo's operator scripts
# bootstrap `src/` the same way (see scripts/run_ai26_step0.py).
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from laclaugpt_data_analysis.agreement import (  # noqa: E402
    agreement_report,
    load_codes_csv,
    partition_coders,
)


def read_kinds(path: str | Path) -> dict[str, str]:
    """Map coder id -> kind from the optional ``kind`` column of the CSV."""
    kinds: dict[str, str] = {}
    with Path(path).open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            coder = (row.get("coder") or "").strip()
            kind = (row.get("kind") or "").strip().lower()
            if coder and kind in ("human", "model"):
                kinds[coder] = kind
    return kinds


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codes", required=True, help="path to the codes CSV (unit,coder,label)")
    parser.add_argument(
        "--model-coders",
        default="",
        help="comma-separated coder ids to treat as models (overrides the kind column)",
    )
    args = parser.parse_args(argv)
    try:
        codes = load_codes_csv(args.codes)
    except OSError as exc:
        print(f"cannot read codes CSV: {exc}", file=sys.stderr)
        return 2
    if not codes:
        print("codes CSV contains no rows", file=sys.stderr)
        return 2
    model_coders = [c.strip() for c in args.model_coders.split(",") if c.strip()]
    human, model = partition_coders(codes, model_coders, kind_by_coder=read_kinds(args.codes))
    report = agreement_report(codes, human_coders=human, model_coders=model)
    report["coders"] = {"human": human, "model": model}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
