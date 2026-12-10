"""Stage 0 CLI: run the gate over a JSONL file and write one namespaced block per record (#841).

    python -m laclaugpt_data_analysis.stage0 \
        --input records.jsonl \
        --config config/stage0/ai26.stage0.example.yaml \
        --out stage0.jsonl --summary

The input is a JSON object per line with at least `source_id` and `text` (or `content`). The output
is the same keys plus a `stage_0` block, so a record can be re-processed without re-fetching and a
reviewer can see exactly what the gate concluded and why. Nothing is deleted, and no network call is
made: the deterministic baseline is the whole of this command.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any, Iterable

from .config_io import dump_config, load_config
from .contract import Stage0Config, Stage0Result
from .runner import run_stage0
from .switches import load_switches

LOGGER = logging.getLogger("laclaugpt.stage0.cli")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{number}: not JSON ({exc.msg})") from exc
            if not isinstance(payload, dict):
                raise ValueError(f"{path}:{number}: expected an object")
            records.append(payload)
    return records


def summarise(results: Iterable[Stage0Result]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    languages: dict[str, int] = {}
    for result in results:
        counts[result.routing] = counts.get(result.routing, 0) + 1
        languages[result.language.code] = languages.get(result.language.code, 0) + 1
    return {"records": sum(counts.values()), "routing": counts, "languages": languages}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 0 preprocessing and relevance gate (#273, #841)"
    )
    parser.add_argument("--input", type=Path, required=True, help="JSONL records: source_id + text")
    parser.add_argument("--config", type=Path, default=None, help="versioned Stage 0 policy YAML")
    parser.add_argument("--out", type=Path, default=None, help="write JSONL here instead of stdout")
    parser.add_argument(
        "--summary", action="store_true", help="print a routing/language summary to stderr"
    )
    parser.add_argument(
        "--print-config", action="store_true", help="print the resolved policy and exit"
    )
    parser.add_argument(
        "--switches",
        choices=["env", "off"],
        default="env",
        help="read the four LACLAUGPT_STAGE0_* switches from the environment (default) or ignore them",
    )
    args = parser.parse_args(argv)

    state = load_switches() if args.switches == "env" else load_switches({})
    config = load_config(args.config) if args.config else Stage0Config()
    # An explicit command is always allowed to run; the switches decide how much it may *do*. With
    # no switch set, the policy file is executed exactly as written.
    if state.enabled:
        config = state.apply(config)
    if state.debug:
        logging.basicConfig(
            level=logging.DEBUG, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s"
        )
    LOGGER.debug(
        "stage0 run profile=%s mode=%s policy=%s switches=%s",
        config.profile,
        config.mode,
        config.policy_version,
        state.describe(),
    )
    if args.print_config:
        print(dump_config(config))
        return 0

    records = _read_jsonl(args.input)
    results = run_stage0(records, config=config)

    lines = []
    for record, result in zip(records, results, strict=True):
        merged = dict(record)
        merged["stage_0"] = result.model_dump(mode="json")
        lines.append(json.dumps(merged, ensure_ascii=False))

    payload = "\n".join(lines) + ("\n" if lines else "")
    if args.out:
        args.out.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)

    if args.summary:
        print(json.dumps(summarise(results), ensure_ascii=False), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
