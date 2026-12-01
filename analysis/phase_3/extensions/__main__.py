"""Run explicitly selected Phase 3 methods on completed core records."""

import argparse
import json
import os
from hashlib import sha256
from pathlib import Path

from analysis.text_model import text_model

from .evidence import read_core


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1-db", required=True)
    parser.add_argument("--phase2-db", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--model")
    parser.add_argument("--output", type=Path, default=Path("data/phase3"))
    for name in ("dna", "sna", "controversy", "rdf"):
        parser.add_argument("--" + name, action="store_true")
    parser.add_argument(
        "--enable", nargs="+", choices=("dna", "sna", "controversy", "rdf"), default=[]
    )
    parser.add_argument("--source", action="append", help="Limit to these source IDs")
    args = parser.parse_args()
    selected = [
        name
        for name in ("dna", "sna", "controversy", "rdf")
        if getattr(args, name) or name in args.enable
    ]
    if not selected:
        return 0
    if not args.model:
        parser.error("--model is required when a method is enabled")
    evidence = read_core(args.phase1_db, args.phase2_db, args.project)
    if args.source:
        if set(args.source) - {item.source_id for item in evidence}:
            parser.error("Some selected sources have no completed core analysis")
        evidence = [item for item in evidence if item.source_id in args.source]
    if not evidence:
        parser.error("No completed core records for this project")
    analyze = text_model(
        os.environ["PHASE3_BASE_URL"],
        args.model,
        os.getenv("PHASE3_API_KEY", ""),
        int(os.getenv("PHASE3_MAX_TOKENS", "8192")),
    )
    from .controversy import controversy
    from .dna import dna
    from .rdf import rdf
    from .sna import sna

    methods = {"dna": dna, "sna": sna, "controversy": controversy, "rdf": rdf}
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "project": args.project,
        "model": args.model,
        "sources": sorted({item.source_id for item in evidence}),
        "input_sha256": sha256(
            json.dumps([item.model_dump() for item in evidence], sort_keys=True).encode()
        ).hexdigest(),
        "methods": {},
    }
    failed = False
    for name in selected:
        try:
            result = methods[name].run(evidence, analyze)
            path = args.output / (name + (".nt" if name == "rdf" else ".json"))
            payload = (
                result
                if name == "rdf"
                else json.dumps(
                    {
                        "project": args.project,
                        "model": args.model,
                        "prompt_sha256": sha256(methods[name].PROMPT.encode()).hexdigest(),
                        "findings": result,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            temporary = path.with_suffix(".tmp")
            temporary.write_text(payload, encoding="utf-8")
            temporary.replace(path)
            if name == "rdf":
                metadata = {
                    "project": args.project,
                    "model": args.model,
                    "prompt_sha256": sha256(methods[name].PROMPT.encode()).hexdigest(),
                }
                path.with_suffix(".json").write_text(
                    json.dumps(metadata, indent=2), encoding="utf-8"
                )
            manifest["methods"][name] = {
                "status": "done",
                "file": path.name,
                "prompt_sha256": sha256(methods[name].PROMPT.encode()).hexdigest(),
            }
            print(f"{name}: {path}")
        except Exception as exc:  # noqa: BLE001 - one optional method must not block others
            print(f"{name} failed: {type(exc).__name__}")
            failed = True
            manifest["methods"][name] = {"status": "failed", "error": type(exc).__name__}
    (args.output / "run.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
