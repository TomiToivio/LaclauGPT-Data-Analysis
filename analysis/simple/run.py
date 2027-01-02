"""
Run the whole pipeline on a JSON file of records.

    python -m analysis.simple.run --input records.json --out out/

Phases 1 and 2 always run. Phase 3 methods are switched on by name:

    --phases dna,sna,controversy,rdf

Input: a JSON list of records, each {"id", "title", "text", "image_url", "video_url"}.

Output, one file per thing, all plain JSON so you can read or edit them by hand:

    out/phase1.json       what each source does with meaning
    out/phase2.json       the Laclauian reading of each source
    out/phase3.json       whichever optional methods you switched on
    out/graph.nt          the RDF graph, one triple per line
"""

import argparse
import json
import pathlib
import sys

from . import (
    llm,
    phase1_social_semiotics,
    phase2_discourse,
    phase3_controversy,
    phase3_dna,
    phase3_rdf,
    phase3_sna,
)

OPTIONAL = ("dna", "sna", "controversy", "rdf")


def run(records, phases=(), ask=llm.ask, boundary="not stated", tie_criterion="stated relation"):
    """Run every phase and return the results as one dict. Pure: no printing, no files."""
    results: dict = {"phase1": [], "phase2": []}

    for record in records:
        description = phase1_social_semiotics.analyse(record, ask=ask)
        results["phase1"].append({"id": record.get("id", ""), "result": description})

        reading = phase2_discourse.analyse(description, ask=ask)
        results["phase2"].append({"id": record.get("id", ""), "result": reading})

    if "dna" in phases:
        statements = []
        for item in results["phase2"]:
            statements += phase3_dna.analyse(item["result"], ask=ask).get("statements", [])
        results["dna"] = {
            "statements": statements,
            "congruence": phase3_dna.congruence(statements),
            "conflict": phase3_dna.conflict(statements),
        }

    if "sna" in phases:
        identities, ties, unconnected = [], [], []
        for record in records:
            network = phase3_sna.analyse(record, ask=ask, tie_criterion=tie_criterion)
            identities += network.get("identities", [])
            ties += network.get("ties", [])
            unconnected += network.get("unconnected", [])
        results["sna"] = {
            "identities": identities,
            "ties": ties,
            "unconnected": unconnected,
            "degrees": phase3_sna.degrees({"ties": ties}),
            "tie_criterion": tie_criterion,
        }

    if "controversy" in phases:
        results["controversy"] = phase3_controversy.analyse(
            results["phase1"] + results["phase2"], ask=ask, boundary=boundary
        )

    if "rdf" in phases:
        results["rdf"] = phase3_rdf.analyse(results)

    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run phases 1-3 on a JSON file of records.")
    parser.add_argument("--input", required=True, help="JSON list of records")
    parser.add_argument("--out", default="out", help="directory to write results into")
    parser.add_argument(
        "--phases",
        default="",
        help="optional phase-3 methods: " + ", ".join(OPTIONAL) + " (empty = phases 1 and 2 only)",
    )
    parser.add_argument("--limit", type=int, default=0, help="only the first N records")
    parser.add_argument("--boundary", default="not stated", help="declared controversy boundary")
    parser.add_argument("--tie-criterion", default="stated relation", help="what counts as a tie")
    args = parser.parse_args(argv)

    phases = [name.strip() for name in args.phases.split(",") if name.strip()]
    unknown = [name for name in phases if name not in OPTIONAL]
    if unknown:
        parser.error("unknown phase-3 method(s): " + ", ".join(unknown))

    records = json.loads(pathlib.Path(args.input).read_text(encoding="utf-8"))
    if args.limit:
        records = records[: args.limit]

    results = run(
        records,
        phases=phases,
        boundary=args.boundary,
        tie_criterion=args.tie_criterion,
    )

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("phase1", "phase2"):
        (out / (name + ".json")).write_text(_json(results[name]), encoding="utf-8")
    if any(key in results for key in OPTIONAL):
        optional = {key: results[key] for key in OPTIONAL if key in results}
        (out / "phase3.json").write_text(_json(optional), encoding="utf-8")
    if "rdf" in results:
        (out / "graph.nt").write_text(
            phase3_rdf.to_ntriples(results["rdf"]["triples"]), encoding="utf-8"
        )

    print(f"records: {len(records)}")
    print(f"phase 1: {len(results['phase1'])}   phase 2: {len(results['phase2'])}")
    for key in OPTIONAL:
        if key in results:
            print(f"phase 3 {key:<11s}: {_count(results[key])}")
    print("written to: " + str(out))
    return 0


def _count(value):
    """A one-line count of whatever a phase-3 method produced."""
    if isinstance(value, dict):
        return ", ".join(f"{len(v)} {k}" for k, v in value.items() if isinstance(v, list))
    return str(value)


def _json(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    sys.exit(main())
