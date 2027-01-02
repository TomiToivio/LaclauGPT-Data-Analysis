"""Golden fixture for `materialize_record` (readability refactor of the projection).

`tests/fixtures/rdf_materialize_golden.json` was captured on the unmodified revision from the
two synthetic test records (the canonical fixture in `test_rdf.py` and the Phase 1 record in
`test_issue_144_rdf_phase1_projection.py`), under three calls. Splitting the projection into
named steps must not change a triple, a named graph, an identifier or a prefix binding.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import rdflib

REPO = Path(__file__).resolve().parents[1]
for path in (str(REPO / "src"), str(REPO), str(REPO / "tests")):
    if path not in sys.path:
        sys.path.insert(0, path)

import test_issue_144_rdf_phase1_projection as phase1  # noqa: E402
import test_rdf  # noqa: E402
from laclaugpt_data_analysis.rdf import materialize_record  # noqa: E402

GOLDEN = json.loads(
    (REPO / "tests" / "fixtures" / "rdf_materialize_golden.json").read_text(encoding="utf-8")
)


def _canonical(dataset):
    triples = set()
    for graph in dataset.graphs():
        for s, p, o in graph:
            clean = lambda term: None if isinstance(term, rdflib.BNode) else str(term)  # noqa: E731
            triples.add((clean(s), str(p), clean(o)))
    return sorted(
        [list(t) for t in triples], key=lambda t: tuple("" if x is None else x for x in t)
    )


def _builder(name: str):
    if name == "rdf_fixture_defaults":
        return test_rdf.fixture()
    return phase1._phase1_record()


def test_projection_matches_the_pre_split_golden() -> None:
    assert GOLDEN, "golden fixture is not empty"
    for entry in GOLDEN:
        dataset = materialize_record(
            _builder(entry["name"]), project_id=entry["project_id"], **entry["kwargs"]
        )
        assert sorted(str(g.identifier) for g in dataset.graphs()) == entry["graph_ids"], entry[
            "name"
        ]
        prefixes = sorted([str(p), str(n)] for p, n in dataset.namespaces())
        assert prefixes == entry["prefixes"], entry["name"]
        assert _canonical(dataset) == entry["triples"], entry["name"]
