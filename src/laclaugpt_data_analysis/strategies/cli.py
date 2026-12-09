"""The shared command line every strategy entry point calls.

    python analytical_strategies/<name>/<name>.py --settings <file> --dry-run
    python analytical_strategies/<name>/<name>.py --settings <file>
    python analytical_strategies/<name>/<name>.py --check

``--dry-run`` reads and reports what would be processed and writes nothing; it does not call a model,
so a rehearsal costs no tokens and cannot produce a result. ``--check`` resolves the settings, says
whether the strategy is enabled, which provider and store it would use, and exits non-zero when the
configuration is unusable — the same posture as the repository's other preflight probes.

There is deliberately no ``--force``: a stored result is identified by its inputs, and overwriting one
would destroy the only record of what the model was shown.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .contract import STRATEGY_RESULT_SCHEMA
from .runner import StrategyDefinition, StrategyRunError, run
from .settings import StrategySettings, StrategySettingsError


def main(definition: StrategyDefinition, argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=definition.title)
    parser.add_argument(
        "--settings",
        type=Path,
        default=definition.settings_path,
        help="strategy settings JSON (default: settings next to this entry point)",
    )
    parser.add_argument("--dry-run", action="store_true", help="read and report; write nothing")
    parser.add_argument("--check", action="store_true", help="preflight only; no model call")
    parser.add_argument("--limit", type=int, default=None, help="process at most N records")
    parser.add_argument(
        "--records-jsonl",
        type=Path,
        default=None,
        help="read local canonical records instead of MongoDB (offline profile)",
    )
    parser.add_argument("--report", type=Path, default=None, help="write the run report here")
    parser.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="export stored results to CSV after the run (sqlite backend)",
    )
    args = parser.parse_args(argv)

    try:
        settings = StrategySettings.load(args.settings, strategy=definition.name)
    except (StrategySettingsError, FileNotFoundError) as exc:
        print(f"settings error: {exc}")
        return 2

    if args.check:
        preflight = _preflight(definition, settings)
        print(json.dumps(preflight, indent=2, sort_keys=True))
        return 0 if preflight["status"] == "ok" else 2

    documents = None
    if args.records_jsonl is not None:
        from .sources import read_from_jsonl

        documents = read_from_jsonl(args.records_jsonl)

    provider = store = None
    if settings.enabled and not args.dry_run:
        from .providers import build_provider
        from .store import open_store

        provider, store = build_provider(settings.provider), open_store(settings)

    try:
        report = run(
            definition,
            settings,
            provider=provider,
            store=store,
            documents=documents,
            limit=args.limit,
            dry_run=args.dry_run,
        )
    except (StrategyRunError, StrategySettingsError, ValueError) as exc:
        print(f"run refused: {exc}")
        return 2
    else:
        if args.csv is not None and hasattr(store, "read"):
            from .store import export_csv

            print(f"csv rows: {export_csv(args.csv, store.read())}")
    finally:
        # The command line owns the store it opened; the runner does not close what it did not build.
        if store is not None:
            store.close()
    payload = report.to_dict()
    print(json.dumps(payload, indent=2, sort_keys=True))
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return 0 if report.failed == 0 else 1


def _preflight(definition: StrategyDefinition, settings: StrategySettings) -> dict[str, object]:
    payload: dict[str, object] = {
        "strategy": definition.name,
        "enabled": settings.enabled,
        "project_id": settings.project_id,
        "provider": settings.provider.kind,
        "model": settings.provider.model,
        "storage": settings.storage.backend,
        "graph_rag": settings.tools.graph_rag,
        "graph_rag_backend": settings.tools.graph_rag_backend,
        "output_schema": f"{definition.name}-output/{definition.version}",
        "envelope_schema": STRATEGY_RESULT_SCHEMA,
        "status": "ok",
        "problems": [],
    }
    problems: list[str] = []
    if not definition.codebook_path.is_file():
        problems.append(f"codebook not found: {definition.codebook_path.name}")
    if settings.tools.graph_rag:
        if settings.tools.graph_rag_backend == "mongo" and settings.storage.backend != "mongo":
            problems.append("graph_rag with the mongo backend requires the mongo profile")
        if settings.tools.graph_rag_backend == "sdk":
            problems.append("graph_rag sdk backend requires a programmatic SDK session")
    if settings.enabled and not settings.provider.model:
        problems.append("provider.model is required")
    payload["problems"] = problems
    payload["status"] = "invalid" if problems else "ok"
    return payload
