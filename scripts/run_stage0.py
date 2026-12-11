#!/usr/bin/env python3
"""Stage 0 CLI: enrich collected items and record the relevance decision (issue #273).

    python scripts/run_stage0.py --items items.json --config config/stage0/ai26.yaml \
        --out stage0.jsonl

Input is a JSON list (or JSONL) of items with at least ``source_id`` and ``text``. Nothing is written
back to any store: Stage 0 here is a batch enrichment that produces a record per item, so it can be
run against a sample, diffed between policy versions and reviewed before it gates anything.

Exit codes: 0 all items processed · 2 bad input · 3 contract violation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from laclaugpt_data_analysis.stage0 import (
    EntityRegistry,
    Stage0Config,
    TopicTaxonomy,
    run_stage0,
)


def _load_items(path: Path) -> list[dict[str, object]]:
    raw = path.read_text(encoding="utf-8")
    if raw.lstrip().startswith("["):
        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError("--items must hold a JSON list")
        return [dict(item) for item in data]
    items = []
    for line in raw.splitlines():
        if line.strip():
            items.append(json.loads(line))
    return items


def build_config(path: Path) -> tuple[Stage0Config, EntityRegistry, TopicTaxonomy]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    language = data.get("language") or {}
    topics = data.get("topics") or {}
    entities = data.get("entities") or {}
    translation = data.get("translation") or {}

    config = Stage0Config(
        project_id=str(data.get("project_id") or "ai26"),
        mode=str(data.get("mode") or "topic_or_entity"),
        policy_version=str(data.get("policy_version") or "stage0-v1"),
        taxonomy_version=str(data.get("version") or ""),
        language_allow=list(language.get("allow") or []),
        language_block=list(language.get("block") or []),
        language_threshold=float(language.get("threshold") or 0.5),
        allow_unknown_language=bool(language.get("allow_unknown", True)),
        topic_threshold=float(topics.get("threshold") or 0.34),
        fuzzy_threshold=float(entities.get("fuzzy_threshold") or 88.0),
        translation_mode=str(translation.get("mode") or "off"),  # type: ignore[arg-type]
        translation_target=str(translation.get("target_language") or "en"),
        translation_glossary={
            str(lang): {str(term): str(gloss) for term, gloss in (entries or {}).items()}
            for lang, entries in (translation.get("glossary") or {}).items()
        },
    )
    registry = EntityRegistry.from_config(
        entities.get("registry") or [],
        fuzzy_threshold=config.fuzzy_threshold,
        fuzzy_margin=float(entities.get("fuzzy_margin") or 6.0),
    )
    taxonomy = TopicTaxonomy.from_config(
        {
            "topics": topics.get("rules") or [],
            "version": config.taxonomy_version,
            "threshold": config.topic_threshold,
        }
    )
    return config, registry, taxonomy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--items", type=Path, required=True, help="JSON list or JSONL of items")
    parser.add_argument("--config", type=Path, default=Path("config/stage0/ai26.yaml"))
    parser.add_argument("--out", type=Path, help="write one JSON record per line here")
    parser.add_argument("--mode", help="override the configured policy mode")
    parser.add_argument(
        "--dry-run", action="store_true", help="process and summarise, write nothing"
    )
    args = parser.parse_args(argv)

    try:
        items = _load_items(args.items)
    except Exception as exc:  # noqa: BLE001 - the CLI reports, it does not traceback
        print(f"ERROR: cannot read items: {exc}", file=sys.stderr)
        return 2
    if not items:
        print("ERROR: no items", file=sys.stderr)
        return 2

    config, registry, taxonomy = build_config(args.config)
    if args.mode:
        config = config.model_copy(update={"mode": args.mode})

    results = run_stage0(items, config=config, registry=registry, taxonomy=taxonomy)

    counts: dict[str, int] = {}
    reasons: dict[str, int] = {}
    for result in results:
        counts[result.routing] = counts.get(result.routing, 0) + 1
        for code in result.reason_codes:
            reasons[code] = reasons.get(code, 0) + 1

    summary = {
        "items": len(results),
        "mode": config.mode,
        "policy_version": config.policy_version,
        "routing": counts,
        "reason_codes": reasons,
        "languages": sorted({result.language.code for result in results}),
    }
    print(json.dumps(summary, ensure_ascii=False))

    if args.dry_run:
        return 0
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8") as handle:
            for result in results:
                handle.write(result.model_dump_json() + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
