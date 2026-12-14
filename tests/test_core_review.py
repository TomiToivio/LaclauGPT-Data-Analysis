"""Private review runner exercised on synthetic sources only."""

import json
from types import SimpleNamespace

import pytest
from analysis.core_output import FIELDS
from analysis.core_review import dataframe, digest, graph, review, save_private
from analysis.review_projection import StructuredProjection, validate_projection
from discourse_theory.step_1_discourse_theory import InputRecord

ITEM = dict(
    source_id="x",
    project_id="ep24",
    language="en",
    text="The Union links wages and housing as One People against the Council.",
)
QUOTE = "Wages and housing unite the people against the Council under One People [text]."
LIMIT = "One statement cannot establish hegemony."
MEMO = QUOTE + " " + LIMIT
SUPPORT = dict(interpretation=QUOTE, evidence_ids=["text"])


def projection():
    kinds = dict(a="demand", b="demand", p="collective_identity", o="opponent", s="signifier")
    edges = [
        ("a", "equivalence", "b"),
        ("a", "identifies_with", "p"),
        ("b", "identifies_with", "p"),
        ("p", "opposes", "o"),
        ("s", "represents_chain", "p"),
    ]
    return dict(
        source_id="x",
        nodes=[dict(id=k, kind=v, label=k, **SUPPORT) for k, v in kinds.items()],
        relations=[dict(source=a, kind=k, target=b, **SUPPORT) for a, k, b in edges],
        signifier_roles=[],
        hegemonic_candidate=None,
        interpretation=QUOTE,
        limitations=[LIMIT],
        populist_logic=dict(
            verdict="supported_candidate",
            explanation=QUOTE,
            evidence_ids=["text"],
            people_id="p",
            frontier_id="o",
            demand_ids=["a", "b"],
        ),
        demand_assessments=[
            dict(
                demand_id=k,
                role="popular",
                satisfaction="unknown",
                response_basis="unknown",
                claimant="Union",
                addressee="Council",
                scope="this statement",
                explanation=QUOTE,
                evidence_ids=["text"],
                response_evidence_ids=[],
                isolation_evidence_ids=[],
            )
            for k in "ab"
        ],
        symbolic_consolidation_evidence_ids=["text"],
        frontier_evidence_ids=["text"],
    )


def analyze(prompt, content):
    return json.dumps(
        dict(
            analysis=ITEM["text"] * 5,
            limitations=["Text only"],
            **{key: [] for key in FIELDS["multimodality"]},
        )
    )


def chat(**kwargs):
    return {"message": {"content": json.dumps(projection()) if "format" in kwargs else MEMO}}


def run(tmp_path, **options):
    args = dict(
        source_url="https://example.org/x",
        workdir=tmp_path,
        model="fixture",
        analyze=analyze,
        chat=chat,
        local_only=True,
        legacy={"Formula_of_populism_us": "old", "us": "unverified"},
    )
    return review(ITEM, **{**args, **options})


def test_round_trip(tmp_path):
    doc = run(tmp_path)
    assert run(tmp_path) == doc
    view = graph(doc)
    ids = {n["id"] for n in view["nodes"]}
    assert all({e["source"], e["target"]} <= ids for e in view["edges"])
    row = dataframe([doc]).iloc[0]
    restored = json.loads(row.canonical_json)
    assert restored == doc["record"]
    assert restored["legacy"]["us"] == "unverified"
    assert restored["analysis"]["formula_of_populism"] is None
    bundle = restored["analysis"]["plugin_results"]["core_review"]
    assert not bundle["evidence_modes"]["video"]
    assert restored["analysis"]["demands"][0]["metadata"]["assessment"]["role"] == "popular"
    assert row.narrative == MEMO
    doc["record"]["analysis"]["plugin_results"]["core_review"]["narrative"] = "changed"
    with pytest.raises(ValueError):
        graph(doc)


def test_private_write(tmp_path):
    collection = pytest.importorskip("mongomock").MongoClient().review.synthetic
    doc = run(tmp_path)
    save_private(collection, doc)
    save_private(collection, doc)
    assert list(collection.find()) == [doc]


@pytest.mark.parametrize(
    "enabled,allowed,status",
    [(False, True, "disabled"), (True, False, "denied"), (True, True, "retrieved")],
)
def test_context(tmp_path, enabled, allowed, status):
    snap = dict(
        project_id="ep24",
        source_id="x",
        items=[
            dict(id="ctx-1", kind="context", text="background", locator="rev/1", source_id="other")
        ],
    )

    def capture(**kw):
        assert ("background" in kw["messages"][1]["content"]) == (
            status == "retrieved" and "format" not in kw
        )
        return chat(**kw)

    doc = run(
        tmp_path,
        chat=capture,
        context_enabled=enabled,
        context_allowed=allowed,
        snapshot=snap,
        snapshot_hash=digest(snap),
    )
    assert doc["record"]["analysis"]["plugin_results"]["core_review"]["context_status"] == status


def test_policy(tmp_path):
    with pytest.raises(PermissionError):
        run(tmp_path, local_only=False)
    with pytest.raises(ValueError):
        run(
            tmp_path, context_enabled=True, context_allowed=True, snapshot={}, snapshot_hash="stale"
        )
    with pytest.raises(ValueError):
        run(tmp_path, chat=lambda **kw: {"message": {"content": "Unfounded [unknown]"}})
    with pytest.raises(ValueError):
        run(
            tmp_path,
            chat=lambda **kw: {"message": {"content": "Other reading [text]"}}
            if "format" not in kw
            else chat(**kw),
        )


def test_ambiguous(tmp_path):
    def resolve(label, scope):
        assert (label, scope) == ("Union", "ep24")
        return SimpleNamespace(as_dict=lambda: dict(status="ambiguous", candidates=["1", "2"]))

    doc = run(
        tmp_path,
        resolver=SimpleNamespace(resolve=resolve),
        registry_revision="v1",
        mentions=["Union"],
    )
    links = doc["record"]["analysis"]["plugin_results"]["core_review"]["entity_link_candidates"]
    assert links[0]["resolution"]["candidates"] == ["1", "2"]


def validate(data):
    record = InputRecord(
        source_id="x",
        evidence=[
            dict(id="text", source_id="x", text="fixture", kind="source_text", locator="1"),
            dict(id="ctx", source_id="other", text="fixture", kind="context", locator="2"),
        ],
    )
    validate_projection(record, StructuredProjection.model_validate(data))


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["relations"].pop(0),
        lambda d: d["relations"].pop(1),
        lambda d: d["relations"].pop(3),
        lambda d: d["relations"].pop(4),
        lambda d: d["nodes"][0].update(evidence_ids=["ctx"]),
        lambda d: d["nodes"][0].update(evidence_ids=["unknown"]),
        lambda d: d["relations"][0].update(target="missing"),
        lambda d: d["relations"][0].update(target="p"),
        lambda d: d["demand_assessments"][0].update(satisfaction="unfulfilled"),
        lambda d: d["demand_assessments"][0].update(role="democratic"),
    ],
)
def test_invalid_claims(change):
    data = projection()
    change(data)
    with pytest.raises(ValueError):
        validate(data)


def test_cooccurrence_and_response():
    data = projection()
    data["relations"] = []
    data["populist_logic"].update(verdict="insufficient_evidence", people_id=None, frontier_id=None)
    data.update(symbolic_consolidation_evidence_ids=[], frontier_evidence_ids=[])
    for d in data["demand_assessments"]:
        d.update(role="undetermined")
    validate(data)
    d.update(role="democratic")
    with pytest.raises(ValueError):
        validate(data)
    d.update(
        isolation_evidence_ids=["text"],
        satisfaction="partial",
        response_basis="reported",
        response_evidence_ids=["text"],
    )
    validate(data)
    d.update(response_basis="observed")
    validate(data)


def test_disconnected_and_derived_only(tmp_path):
    data = projection()
    data["nodes"].append({**data["nodes"][0], "id": "c"})
    data["demand_assessments"].append({**data["demand_assessments"][0], "demand_id": "c"})
    data["relations"].append({**data["relations"][1], "source": "c"})
    data["relations"].append({**data["relations"][0], "target": "c"})
    data["populist_logic"]["demand_ids"] = ["b", "c"]
    with pytest.raises(ValueError):
        validate(data)

    def derived(**kwargs):
        response = chat(**kwargs)
        response["message"]["content"] = response["message"]["content"].replace(
            "text", "description"
        )
        return response

    with pytest.raises(ValueError, match="Derived descriptions"):
        run(tmp_path, chat=derived)


def test_source_revision_and_empty_item(tmp_path):
    run(tmp_path)
    with pytest.raises(ValueError):
        run(tmp_path, source_url="https://example.org/other")
    with pytest.raises(ValueError):
        review(
            {**ITEM, "text": ""},
            workdir=tmp_path / "empty",
            source_url="synthetic://empty",
            local_only=True,
            model="fixture",
            chat=chat,
            analyze=analyze,
        )


def test_review_document_tracks_prompts():
    from pathlib import Path

    from analysis.core_review import NARRATIVE_SYSTEM_PROMPT, SYSTEM_PROMPT, system_prompt, versions

    spec = (Path(__file__).resolve().parents[1] / "docs/CORE_STAGES_ONTOLOGY_REVIEW.md").read_text()
    for value in (
        NARRATIVE_SYSTEM_PROMPT,
        SYSTEM_PROMPT,
        system_prompt("multimodality"),
        *versions().values(),
    ):
        assert value in spec
