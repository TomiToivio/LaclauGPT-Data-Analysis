"""Run Phase 2 independently from a persisted Phase 1 database."""

import argparse
from pathlib import Path

from analysis.text_model import text_model

from . import DiscourseStore, from_phase1, run_phase_2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1-db", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=Path("data/phase2/results.sqlite"))
    parser.add_argument("--project", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    item = from_phase1(args.phase1_db, project_id=args.project, source_id=args.source)
    result = run_phase_2(item, DiscourseStore(args.db), analyze=text_model(2, args.model))
    print(result.model_dump_json(indent=2))
    return int(result.status == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
