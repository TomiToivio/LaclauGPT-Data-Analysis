"""Turn collected documents into phase-1 items, using the media already staged on this host (#581 → #675).

Phase 1 does not care where an item came from; it wants text, a video path, and a project. The collector already
wrote the sixteen-field record and already downloaded the bytes — this reads both, so a pilot can be analysed
without waiting for Allas and without a second copy of the download logic.

    python -m analysis.phase_1.tools.from_collection --limit 2 --run

Two things it refuses to do: invent media (a document whose staged file is missing is reported and skipped, not
passed along as text-only) and print source text (counts, ids and paths only — the corpus stays out of logs).

The staging path is derived the same way `collection/tiktok/download.py` derives it: `sha256(source_url)` under the
collector's staging directory. If that ever diverges, this reports a missing file rather than guessing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:  # running as a script rather than as a module
    sys.path.insert(0, str(REPO_ROOT))

from analysis.phase_1.social_semiotics import Phase1Store, SourceItem, run_phase_1  # noqa: E402
from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env  # noqa: E402


def staged_path(source_url: str, staging_dir: Path) -> Path:
    return staging_dir / (hashlib.sha256(source_url.encode("utf-8")).hexdigest() + ".mp4")


def items_from_documents(
    documents: list[dict], *, staging_dir: Path
) -> tuple[list[SourceItem], list[tuple[str, str]]]:
    """Build one item per document; report, rather than hide, the ones whose media is not there."""
    items: list[SourceItem] = []
    missing: list[tuple[str, str]] = []
    for document in documents:
        projects = document.get("source_project") or []
        if not projects:
            missing.append((document.get("source_url", "?"), "no project label"))
            continue
        video = staged_path(document["source_url"], staging_dir)
        if not video.is_file():
            # A TikTok record without its bytes is not a text-only item; saying so keeps the run honest.
            missing.append((document["source_url"], "staged media missing"))
            continue
        items.append(
            SourceItem(
                source_id=document["source_url"],
                project_id=projects[0],
                text=document.get("source_text") or "",
                title=document.get("source_title") or "",
                video_path=str(video),
            )
        )
    return items, missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=2, help="how many items to analyse")
    parser.add_argument("--staging", type=Path, default=Path("data/tiktok-staging"))
    parser.add_argument(
        "--database", default=os.environ.get("LACLAUGPT_MONGODB_DATABASE", "laclaugpt")
    )
    parser.add_argument("--collection", default="laclaugpt_data_collection")
    parser.add_argument("--run", action="store_true", help="actually call the model")
    parser.add_argument("--out", type=Path, default=Path("data/exports/phase_1_tiktok"))
    args = parser.parse_args(argv)

    import pymongo

    uri = os.environ.get("LACLAUGPT_MONGODB_URI", "")
    if not uri:
        print(
            "LACLAUGPT_MONGODB_URI is not set; source the collector's environment file",
            file=sys.stderr,
        )
        return 2
    collection = pymongo.MongoClient(uri)[args.database][args.collection]
    projection = {"source_text": 1, "source_title": 1, "source_project": 1, "source_url": 1}
    documents = list(collection.find({}, projection).limit(args.limit))

    items, missing = items_from_documents(documents, staging_dir=args.staging)
    print(f"documents {len(documents)}, usable {len(items)}, skipped {len(missing)}")
    for url, why in missing:
        print(f"  skipped {url}: {why}")
    if not items:
        return 1
    if not args.run:
        for item in items:
            print(
                f"  would analyse {item.source_id} ({item.project_id}, {len(item.text)} chars of caption)"
            )
        return 0

    store = Phase1Store(args.out / "phase_1.sqlite")
    for item in items:
        result = run_phase_1(item, store, analyze=endpoint_analyze_from_env())
        record = {
            "source_id": item.source_id,
            "failed": [step.step for step in result.failed],
            "modes": result.modes,
            "analysis_chars": len(result.analysis),
            "analysis": result.analysis,
        }
        target = args.out / (hashlib.sha256(item.source_id.encode()).hexdigest()[:12] + ".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"  {item.source_id}: modes={result.modes} chars={len(result.analysis)} failed={record['failed']} -> {target}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
