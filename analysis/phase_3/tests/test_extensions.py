import json

import pytest
from analysis.phase_3.extensions.controversy import controversy
from analysis.phase_3.extensions.dna import dna
from analysis.phase_3.extensions.rdf import rdf
from analysis.phase_3.extensions.sna import sna

SOURCE = "https://example.org/post"
CORPUS = {
    SOURCE: {
        "preprocess.text": "Alice supports open models.",
        "discourse_analysis.analysis": "Alice endorses open models.",
    }
}


def ref(step="preprocess.text", quote="Alice supports open models."):
    return {"source_id": SOURCE, "step": step, "quote": quote}


@pytest.mark.parametrize(
    ("method", "row"),
    [
        (dna.run, {"actor": "Alice", "claim": "open models", "stance": "support"}),
        (sna.run, {"actor": "Alice", "target": "Example", "relation": "mentions"}),
        (
            controversy.run,
            {"issue": "AI", "actor": "Alice", "claim": "open models", "relation": "supports"},
        ),
    ],
)
def test_extraction(method, row):
    row["evidence"] = ref()
    assert method(CORPUS, lambda *_: json.dumps([row])) == [row]
    row["evidence"]["quote"] = "invented"
    with pytest.raises(ValueError, match="Evidence quote"):
        method(CORPUS, lambda *_: json.dumps([row]))


def test_rdf_cross_step_links():
    rows = [
        {"label": "Alice", "kind": "person", "evidence": ref()},
        {
            "label": "Alice",
            "kind": "person",
            "evidence": ref("discourse_analysis.analysis", "Alice endorses open models."),
        },
    ]
    graph = rdf.run(CORPUS, lambda *_: json.dumps(rows))
    assert "possibleMatch" in graph
    assert "preprocess.text" in graph and "discourse_analysis.analysis" in graph
    assert "sameAs" not in graph


def test_empty_is_valid():
    for method in (dna.run, sna.run, controversy.run):
        assert method(CORPUS, lambda *_: "[]") == []
    assert rdf.run(CORPUS, lambda *_: "[]") == ""
