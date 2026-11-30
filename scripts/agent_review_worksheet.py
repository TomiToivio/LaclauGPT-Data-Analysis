#!/usr/bin/env python
"""Build and score a human-review worksheet for AI26 agent output (issue #602).

    build   items.jsonl --out review/ --size 20 --seed 20261130
    ingest  review/scores.csv --manifest review/manifest.json --out review/record.json

`build` writes `worksheet.csv` (for scoring in a spreadsheet), `worksheet.md` (the same, readable) and
`manifest.json` (the reproducible sample). `ingest` validates the scored rows and writes the record, refusing
to mark it publishable when the sample is single-reviewed or the rows are malformed.

Items are JSON lines, one agent output each:

    {"item_id": "...", "role": "discourse-cartographer", "operation": "analysis.trends",
     "window_start": "...", "window_end": "...", "verdict": "comparable", "question": "...",
     "numbers": {...}, "evidence_refs": ["record:..."], "interpretation": "...",
     "model_revision": "...", "prompt_revision": "..."}
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from laclaugpt_data_analysis.agent_review import (  # noqa: E402
    REVIEW_COLLECTION,
    ReviewItem,
    ReviewRepository,
    ingest_scores,
    review_record,
    stratified_sample,
    worksheet_csv,
    worksheet_markdown,
    worksheet_rows,
)


def load_items(path: Path) -> list[ReviewItem]:
    items: list[ReviewItem] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{number}: invalid JSON ({exc.msg})") from exc
        items.append(
            ReviewItem(
                item_id=str(payload["item_id"]),
                role=str(payload.get("role") or ""),
                operation=str(payload.get("operation") or ""),
                window_start=str(payload.get("window_start") or ""),
                window_end=str(payload.get("window_end") or ""),
                verdict=str(payload.get("verdict") or ""),
                question=str(payload.get("question") or ""),
                numbers=payload.get("numbers") or {},
                evidence_refs=tuple(str(ref) for ref in payload.get("evidence_refs") or ()),
                interpretation=str(payload.get("interpretation") or ""),
                model_revision=str(payload.get("model_revision") or ""),
                prompt_revision=str(payload.get("prompt_revision") or ""),
                stratum=str(payload.get("stratum") or ""),
            )
        )
    return items


def cmd_build(args: argparse.Namespace) -> int:
    items = load_items(Path(args.items))
    sample, manifest = stratified_sample(items, size=args.size, seed=args.seed)
    rows = worksheet_rows(sample, seed=args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    (out / "worksheet.csv").write_text(worksheet_csv(rows), encoding="utf-8")
    (out / "worksheet.md").write_text(worksheet_markdown(rows, manifest=manifest), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"sampled {len(sample)} of {len(items)} items → {out}")
    print(
        f"manifest {manifest['manifest_sha256'][:16]} seed {manifest['seed']} strata {manifest['strata']}"
    )
    unscorable = sum(1 for row in rows if row["reviewable"] != "yes")
    if unscorable:
        print(f"{unscorable} item(s) flagged unscorable (no evidence references)")
    return 0


def _review_repository() -> ReviewRepository:
    """Open the private review collection only when the operator asked to persist."""
    from pymongo import MongoClient

    uri = os.environ.get("LACLAUGPT_MONGODB_URI")
    database = os.environ.get("LACLAUGPT_MONGODB_DATABASE")
    if not uri or not database:
        raise SystemExit(
            "LACLAUGPT_MONGODB_URI and LACLAUGPT_MONGODB_DATABASE must be set for --save"
        )
    collection = MongoClient(uri)[database][REVIEW_COLLECTION]
    repository = ReviewRepository(collection)
    repository.ensure_indexes()
    return repository


def cmd_ingest(args: argparse.Namespace) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    blind_ids = {f"R{position:03d}" for position in range(1, int(manifest.get("size") or 0) + 1)}
    with Path(args.scores).open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    scores, problems = ingest_scores(rows, valid_ids=blind_ids, reviewers_expected=args.reviewers)
    record = review_record(
        manifest=manifest, scores=scores, problems=problems, reviewers_expected=args.reviewers
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    for problem in problems:
        print(f"problem: {problem}")
    print(json.dumps(record["summary"], indent=2))
    print(f"publishable: {record['publishable']} → {out}")
    if args.save:
        persisted = _review_repository().save(record)
        print(f"saved review {persisted['review_id']} to {REVIEW_COLLECTION}")
    return 0 if record["publishable"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser(
        "build", help="draw a reproducible stratified sample and write the worksheet"
    )
    build.add_argument("items")
    build.add_argument("--out", default="review")
    build.add_argument("--size", type=int, default=20)
    build.add_argument("--seed", type=int, default=20261130)
    build.set_defaults(func=cmd_build)

    ingest = sub.add_parser("ingest", help="validate scored rows and write the review record")
    ingest.add_argument("scores")
    ingest.add_argument("--manifest", required=True)
    ingest.add_argument("--out", default="review/record.json")
    ingest.add_argument("--reviewers", type=int, default=2)
    ingest.add_argument(
        "--save",
        action="store_true",
        help=f"persist to {REVIEW_COLLECTION} using LACLAUGPT_MONGODB_URI/_DATABASE",
    )
    ingest.set_defaults(func=cmd_ingest)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
