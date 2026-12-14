import io
import json

import pandas as pd
import pytest
from analysis.core_output import FIELDS, analyze_core

from laclaugpt_data_analysis.ep24_reprocessing import EP24_LEGACY_COLUMNS
from laclaugpt_data_analysis.ontology import attach_core, convert_ep24, enrich, project
from laclaugpt_data_analysis.public_wikidata import fetch_public_batch


def test_legacy_roundtrip():
    frame = pd.DataFrame(
        [
            {
                **dict.fromkeys(EP24_LEGACY_COLUMNS, pd.NA),
                "video_id": "00012",
                "recording_date": "2024-01-01",
                "whisper_language": "hu",
                "topics": "justice",
                "positive": 0,
                "formula_of_populism_us": "we",
                "manifestoberta_predicted_class": "X",
                "frame_2": "flag",
                "extra": "unmapped",
            },
            {"whisper_language": "pt"},
        ],
        index=[3, 3],
    )
    result = convert_ep24(frame)
    pd.testing.assert_frame_equal(result.drop(columns="lg_source_v1"), frame)
    first, second = result.lg_source_v1
    assert first["schema"]["identifier"] == "00012"
    assert "datePublished" not in first["schema"]
    assert set(first["tags"]) == {"HU", "EU"} and second["tags"] == ["EU"]
    assert first["legacy"]["interpretations"] == {"formula_of_populism_us": "we"}
    assert first["legacy"]["topics"] == {"topics": "justice"}
    assert first["legacy"]["sentiment"] == {"positive": 0}
    assert first["legacy"]["observations"] == {"frame_2": "flag"}
    assert first["legacy"]["classifiers"] == {"manifestoberta_predicted_class": "X"}
    assert first["discourse_theory"] is first["multimodality"] is None
    json.dumps(first, allow_nan=False)
    with pytest.raises(ValueError):
        convert_ep24(result)


def test_source():
    view = project(
        {
            "content": {"text": " Å", "language": "fi-FI", "media_references": [{"kind": "image"}]},
            "source": {"author": "handle"},
            "tags": ["AI", "AI", "HU"],
        }
    )
    assert set(view["tags"]) == {"AI", "FI", "HU", "EU"}
    assert view["schema"]["image"] == [{"@type": "ImageObject"}]
    assert "author" not in view["schema"] and view["account"] == "handle"
    post = project(
        {"videoId": "007", "videoDuration": 12, "createTimeISO": "2024-05-01", "likeCount": 0}
    )["schema"]
    assert post["identifier"] == "007" and post["video"][0]["duration"] == "PT12S"
    assert post["datePublished"] == "2024-05-01"
    assert post["interactionStatistic"][0]["userInteractionCount"] == 0


def test_context():
    registry = {
        "org": {
            "version": "1",
            "schema_type": "Organization",
            "qid": "Q42",
            "approved_public": True,
        },
        "private": {"qid": "Q11", "approved_public": False},
    }

    def fake(req, timeout):
        assert "Q42" in req.full_url and "Q11" not in req.full_url and "Acme" not in req.full_url
        return io.BytesIO(b'{"entities":{"Q42":{"id":"Q42","lastrevid":10,"claims":{"P31":[]}}}}')

    cache = fetch_public_batch(registry, opener=fake)
    v = project({"text": "Å Acme"})
    m = dict(
        surface="Acme",
        span=dict(start=2, end=6),
        native_label="ORG",
        type_id="organisation",
        type_source="spacy_label",
        canonical_id="org",
        resolution="resolved",
    )

    def context(**changes):
        return enrich(v, [{**m, **changes}], registry=registry, entities=cache)["context"][0]

    assert context()["wikidata"]["revision"] == 10
    assert context(native_label="PER")["wikidata"] is None
    assert context(resolution="abstained", canonical_id=None)["wikidata"] is None
    assert (
        context(native_label="NORP", resolution="abstained", canonical_id=None)["schema_hint"]
        is None
    )
    with pytest.raises(ValueError):
        context(surface="ACME")
    assert v["context"] == []


def test_core():
    def result(phase):
        return analyze_core(
            phase,
            "source",
            lambda *_: json.dumps(
                dict(analysis="synthetic", limitations=[], **dict.fromkeys(FIELDS[phase], []))
            ),
        )

    v = project({"source_id": "1"})
    one, two = result("multimodality"), result("discourse_theory")
    assert attach_core(v, multimodality=one, discourse_theory=two)["discourse_theory"] == two
    with pytest.raises(ValueError):
        attach_core(v, multimodality=two)


def test_spacy_boundary(monkeypatch):
    from types import SimpleNamespace

    from laclaugpt_data_analysis.ontology import from_ner
    from laclaugpt_data_analysis.stage0 import ai26_screen

    span = SimpleNamespace(text="Test", start_char=0, end_char=4, label_="PER")
    monkeypatch.setattr(
        ai26_screen, "ner_model", lambda lang: lambda text: SimpleNamespace(ents=[span])
    )
    (record,) = ai26_screen.extract_entities("Test", "fi", None)
    view = enrich(project({"text": "Test"}), [from_ner(record)], registry={}, entities={})
    assert view["context"][0]["schema_hint"] == "Person"
    assert view["context"][0]["mention"]["privacy_class"] == "anonymous"


def test_shared_schema_when_checked_out():
    from pathlib import Path

    import jsonschema

    path = Path(__file__).resolve().parents[2] / "LaclauGPT/schemas/lg-source.v1.schema.json"
    if not path.exists():
        pytest.skip("shared schema checkout unavailable")
    schema = json.loads(path.read_text())
    jsonschema.Draft202012Validator.check_schema(schema)
    projected = convert_ep24(
        pd.DataFrame([{"videoId": "0001", "whisper_language": "pl", "topics": "AI"}])
    ).lg_source_v1[0]
    jsonschema.validate(projected, schema)
    results = {
        p: analyze_core(
            p,
            "sample",
            lambda *_, p=p: json.dumps(
                dict(analysis="sample", limitations=[], **dict.fromkeys(FIELDS[p], []))
            ),
        )
        for p in FIELDS
    }
    combined = attach_core(projected, **results)
    jsonschema.validate(combined, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**combined, "multimodality": None}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**combined, "phase_3": {}}, schema)
