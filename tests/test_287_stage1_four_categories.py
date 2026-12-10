"""#287: Stage 1 as one comprehensive description, in the four categories the owner specified.

Visual, audio, action and semiotic content, each with its own affect, plus a summary that stands alone —
because the media is not opened again. The schema can require the fields; these tests check that the
requirements mean something.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import pytest
from multimodality.stage1_output import Stage1Description, parse_timestamp
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA = REPO_ROOT / "multimodality" / "schemas" / "mm_analysis_v1.json"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "mm_analysis_synthetic_v1.json"
PROMPT = REPO_ROOT / "multimodality" / "system_prompts" / "mm_stage1_description.md"

SEGMENT = {
    "start": "00:00:00.000",
    "end": "00:00:06.500",
    "visual_content": "A person in a dark jacket stands in front of a blank concrete wall, framed from the chest up.",
    "visual_affect": "Direct address, still posture, no smile: attention without warmth.",
    "audio_content": "The speaker tells the viewer, in Finnish, that the electricity bill has doubled.",
    "audio_affect": "Steady voice, slightly raised at the end of the sentence.",
    "action_content": "One actor speaks to the camera; no second actor. At 4.2 s the hand rises to shoulder height.",
    "action_affect": "Emphasis, not aggression.",
    "semiotic_content": "Frontal framing and direct gaze address the viewer as an addressee.",
    "intelligibility": "clear",
}

DESCRIPTION = {
    "summary": "A speaker addresses the camera in a plain room and complains about electricity prices.",
    "modes_described": ["video", "speech", "face", "gesture"],
    "segments": [copy.deepcopy(SEGMENT)],
    "unreceivable_modes_note": "",
}


@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ the schema


def test_the_fixture_carries_all_four_categories(schema: dict) -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    jsonschema.validate(record, schema)
    stage1 = record["stages"]["stage1_description"]
    assert stage1["summary"].strip()
    for segment in stage1["segments"]:
        for key in (
            "visual_content",
            "visual_affect",
            "audio_content",
            "audio_affect",
            "action_content",
            "action_affect",
            "semiotic_content",
        ):
            assert segment[key].strip(), f"{key} is empty"


def test_a_segment_without_action_content_is_rejected(schema: dict) -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    del record["stages"]["stage1_description"]["segments"][0]["action_content"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(record, schema)


def test_a_segment_without_an_affect_is_rejected(schema: dict) -> None:
    for key in ("visual_affect", "audio_affect", "action_affect"):
        record = json.loads(FIXTURE.read_text(encoding="utf-8"))
        del record["stages"]["stage1_description"]["segments"][0][key]
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(record, schema)


def test_a_stage1_without_a_summary_is_rejected(schema: dict) -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    del record["stages"]["stage1_description"]["summary"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(record, schema)


def test_the_old_activity_field_is_no_longer_accepted(schema: dict) -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    segment = record["stages"]["stage1_description"]["segments"][0]
    segment["activity_and_events"] = segment.pop("action_content")
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(record, schema)


# ------------------------------------------------------------------ the model


def test_timestamps_are_parsed_and_refused_when_malformed() -> None:
    assert parse_timestamp("00:01:02.500") == 62_500
    for bad in ("1:02:03.000", "00:01:02", "00:01:02.50", "aa:bb:cc.ddd"):
        with pytest.raises(ValueError):
            parse_timestamp(bad)


def test_a_complete_description_validates() -> None:
    parsed = Stage1Description.model_validate(copy.deepcopy(DESCRIPTION))
    assert parsed.segments[0].action_content.startswith("One actor speaks")


def test_an_empty_category_is_rejected() -> None:
    description = copy.deepcopy(DESCRIPTION)
    description["segments"][0]["semiotic_content"] = "  "
    with pytest.raises(ValidationError):
        Stage1Description.model_validate(description)


def test_a_segment_that_does_not_advance_is_rejected() -> None:
    description = copy.deepcopy(DESCRIPTION)
    description["segments"][0]["end"] = "00:00:00.000"
    with pytest.raises(ValidationError, match="does not advance"):
        Stage1Description.model_validate(description)


def test_a_gap_between_segments_is_rejected() -> None:
    description = copy.deepcopy(DESCRIPTION)
    second = copy.deepcopy(SEGMENT)
    second.update({"start": "00:00:07.000", "end": "00:00:12.000"})
    description["segments"].append(second)
    with pytest.raises(ValidationError, match="leaves a gap"):
        Stage1Description.model_validate(description)


def test_an_overlap_between_segments_is_rejected() -> None:
    description = copy.deepcopy(DESCRIPTION)
    second = copy.deepcopy(SEGMENT)
    second.update({"start": "00:00:05.000", "end": "00:00:09.000"})
    description["segments"].append(second)
    with pytest.raises(ValidationError, match="overlaps"):
        Stage1Description.model_validate(description)


def test_contiguous_segments_are_accepted() -> None:
    description = copy.deepcopy(DESCRIPTION)
    second = copy.deepcopy(SEGMENT)
    second.update({"start": "00:00:06.500", "end": "00:00:12.000"})
    description["segments"].append(second)
    parsed = Stage1Description.model_validate(description)
    assert len(parsed.segments) == 2


def test_an_unknown_mode_is_rejected_by_the_schema(schema: dict) -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    record["stages"]["stage1_description"]["modes_described"] = ["hologram"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(record, schema)


# ------------------------------------------------------------------ the prompt


def test_the_prompt_names_the_four_categories_and_the_no_reprocessing_rule() -> None:
    flat = " ".join(PROMPT.read_text(encoding="utf-8").split())
    for heading in ("Visual Content", "Audio Content", "Action Content", "Semiotic Content"):
        assert heading in flat, f"the prompt does not name {heading}"
    assert "will not be opened again" in flat
    assert "interaction between two actors" in flat
    assert "one actor acting upon" in flat
    assert "affect" in flat.lower()
    assert "Saussure" in flat
    assert "## Rules" in flat
