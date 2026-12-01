"""Run only explicitly selected Phase 3 methods on completed core records."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from analysis.text_model import text_model

from .controversy import controversy
from .dna import dna
from .evidence import read_corpus, system_prompt
from .rdf import rdf
from .sna import sna

METHODS = {"dna": dna, "sna": sna, "controversy": controversy, "rdf": rdf}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1-db", type=Path, required=True)
    parser.add_argument("--phase2-db", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, default=Path("data/phase3"))
    parser.add_argument("--enable", nargs="+", choices=METHODS, required=True)
    parser.add_argument(
        "--source",
        action="append",
        required=True,
        help="Source ID in the bounded corpus; repeat for more sources",
    )
    args = parser.parse_args()
    corpus = read_corpus(args.phase1_db, args.phase2_db, args.project)
    missing = set(args.source) - corpus.keys()
    if missing:
        parser.error("Some selected sources have no completed core analysis")
    corpus = {source: corpus[source] for source in args.source}
    analyze = text_model(3, args.model)
    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output / "run.json"
    if manifest_path.exists():
        parser.error("Choose a fresh output directory for each run")
    manifest = {
        "project": args.project,
        "sources": args.source,
        "model": args.model,
        "input_sha256": sha256(json.dumps(corpus, sort_keys=True).encode()).hexdigest(),
        "methods": {},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    failed = False
    for name in dict.fromkeys(args.enable):
        try:
            method = METHODS[name]
            result = method.run(corpus, analyze)
            output = args.output / ("rdf.nt" if name == "rdf" else f"{name}.json")
            output.write_text(
                result if name == "rdf" else json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            manifest["methods"][name] = {
                "status": "done",
                "file": output.name,
                "prompt_sha256": sha256(system_prompt(method.PROMPT).encode()).hexdigest(),
            }
            print(f"{name}: {output}")
        except Exception as exc:  # noqa: BLE001 - independent methods must continue
            failed = True
            manifest["methods"][name] = {"status": "failed", "error": type(exc).__name__}
            print(f"{name}: failed ({type(exc).__name__})")
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
