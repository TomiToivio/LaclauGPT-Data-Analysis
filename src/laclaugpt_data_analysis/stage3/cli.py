"""CLI for the optional Stage 3 post-processing chain."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import load_config
from .pipeline import Stage3Unavailable, run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="laclaugpt-stage3",
        description=(
            "Optional, disabled-by-default Stage 3: read completed Stage 1/2 JSONL, "
            "build a discursive-material knot and an assemblage graph."
        ),
    )
    parser.add_argument("--config", required=True, help="Stage 3 YAML config")
    parser.add_argument("--input", required=True, help="completed CanonicalRecord/analysis JSONL")
    parser.add_argument("--output", required=True, help="derived output directory")
    parser.add_argument("--dry-run", action="store_true", help="print counts and write nothing")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_config(args.config)
    try:
        result = run(config, input_path=args.input, output_dir=args.output, dry_run=args.dry_run)
    except (Stage3Unavailable, FileNotFoundError, ValueError) as exc:
        print(f"stage3: {exc}")
        return 2
    summary = {
        "project_id": result.snapshot.project_id,
        "records": result.snapshot.record_count,
        "components": len(result.knot.components),
        "relations": len(result.knot.relations),
        "assemblages": len(result.knot.assemblages),
        "graph_nodes": result.graph_nodes,
        "graph_edges": result.graph_edges,
        "normalization": result.normalization_status,
        "rag": result.rag_status,
        "dry_run": result.dry_run,
        "output_dir": str(Path(result.output_dir)),
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
