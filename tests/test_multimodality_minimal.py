"""Functionality tests for the minimal Multimodality stage (#905).

No network, no database, no ffmpeg, no private material: the model call, the transcript and
the frame extraction are injected, and the storage tests use a temporary SQLite file.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from multimodality.minimal_pipeline import (
    normalize,
    providers,
    run,
    shared,
    step_1_extract,
    step_2_video,
    step_3_frame,
    step_4_semiotics,
    step_5_store,
)
from multimodality.minimal_pipeline import (
    record as record_module,
)

# --------------------------------------------------------------------------- fixtures


def build_record(**overrides) -> dict:
    """A small but complete record: one actor, one action, one affect, one signifier."""
    payload = {
        "schema_version": "mm-minimal-1",
        "source": {
            "source_url": "https://example.org/post/1",
            "record_id": "r1",
            "project_id": "ai26",
            "platform": "tiktok",
            "captured_at": "2026-12-01T10:00:00Z",
            "language": "fi",
            "media_type": "video",
            "duration_s": 18.0,
            "modes_present": ["speech", "image", "moving_image"],
            "modes_missing": ["music"],
        },
        "keyframe": {"requested_at_s": 1.0, "actual_at_s": 1.0, "sha256": "a" * 64},
        "analysis": {
            "context": "A short statement to camera about a budget decision.",
            "actors": [
                {
                    "id": "a1",
                    "label": "Keskusta",
                    "kind": "organisation",
                    "role": "actor",
                    "description": "A party named in the speech and shown on a banner.",
                    "evidence": [
                        {
                            "kind": "transcript",
                            "locator": "00:00:02.000-00:00:05.000",
                            "quote": "Keskusta",
                        }
                    ],
                    "confidence": "high",
                }
            ],
            "actions": [
                {
                    "id": "x1",
                    "actor_id": "a1",
                    "action": "promises",
                    "target": "voters",
                    "modes": ["speech"],
                }
            ],
            "affects": [
                {
                    "id": "f1",
                    "actor_id": "a1",
                    "cue": "voice_quality",
                    "display": "voice raised at 00:00:07",
                    "label": "urgency",
                    "valence": "negative",
                    "interpretation": True,
                    "evidence": [{"kind": "transcript", "locator": "00:00:07.000", "quote": ""}],
                }
            ],
            "signifiers": [
                {
                    "id": "s1",
                    "surface": "meidän ihmiset",
                    "signified": "the public the speaker claims to represent",
                    "modes": ["speech"],
                    "political_or_ideological": True,
                    "laclau_candidate": "empty",
                    "reasoning": "candidate: the referent is not specified",
                    "evidence": [
                        {"kind": "transcript", "locator": "00:00:09.000", "quote": "meidän ihmiset"}
                    ],
                    "confidence": "medium",
                }
            ],
            "interaction": {
                "gaze": "demand",
                "social_distance": "close_social",
                "angle": "eye_level",
            },
            "composition": {"salient": ["speaker's face"], "framing": "weak"},
            "multimodal_relations": [
                {
                    "relation": "tension",
                    "description": "The speech promises, the overlay shows a cut.",
                    "modes": ["speech", "writing"],
                }
            ],
            "narrative": "A promise followed by a warning.",
            "limitations": ["Music was not accessible."],
        },
        "provenance": {
            "provider": "qwen_cloud",
            "model": "qwen3.8-flash",
            "endpoint": "https://example.invalid/v1",
            "prompt_id": "mm-minimal/04_social_semiotics",
            "prompt_sha256": "b" * 64,
            "created_at": "2026-12-14T10:00:00+00:00",
        },
        "review": {"status": "model_draft"},
    }
    payload.update(overrides)
    return payload


def step1_payload(tmp_path: Path, *, media_type: str = "video", media: Path | None = None) -> dict:
    """A Step 1 payload shaped exactly as step_1_extract.preprocess returns it."""
    media = media or (tmp_path / "clip.mp4")
    if media_type in {"video", "image"} and not media.is_file():
        media.write_bytes(b"\x00")
    material = shared.Material.from_dict(
        {
            "source_url": "https://example.org/post/1",
            "project_id": "ai26",
            "platform": "tiktok",
            "language": "fi",
            "text": "Budjetti ratkaisee.",
            "media_path": str(media) if media_type in {"video", "image"} else "",
            "media_type": media_type,
        }
    )
    return step_1_extract.preprocess(
        material,
        tmp_path,
        transcribe=lambda path: {
            "text": "[  0.00s ->  3.00s] Budjetti ratkaisee.",
            "backend": "fake",
        },
        extract_frame=fake_extract_frame,
    )


def fake_extract_frame(video: Path, at: float, destination: Path) -> tuple[Path, float]:
    """Stand-in for ffmpeg: writes one byte and reports the position it was asked for."""
    Path(destination).write_bytes(b"jpegbytes")
    return Path(destination), float(at)


class FakeComplete:
    """Records every model call and answers from a queue of canned texts."""

    def __init__(self, answers: list[str] | None = None, default: str = "answer") -> None:
        self.answers = list(answers or [])
        self.default = default
        self.calls: list[dict] = []

    def __call__(self, config, *, system, user, images=(), model=None, max_tokens=4096):
        self.calls.append(
            {
                "provider": config.name,
                "system": system,
                "user": user,
                "images": tuple(images),
                "model": model,
            }
        )
        text = self.answers.pop(0) if self.answers else self.default
        return text, {
            "provider": config.name,
            "model": model or config.text_model,
            "endpoint": config.base_url,
        }


# --------------------------------------------------------------------------- providers


def test_provider_presets_and_host_routing(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
    config = providers.resolve("qwen_cloud")
    assert config.text_model == "qwen3.8-flash"
    assert config.endpoint.endswith("/chat/completions")

    noopunk = providers.resolve(host="noopunk", api_key="k")
    assert noopunk.name == "qwen_cloud" and noopunk.skip_media is False

    laskin = providers.resolve(host="laskin")
    assert laskin.name == "ollama_local" and laskin.skip_media is True


def test_provider_refuses_unknown_names_and_missing_credentials(monkeypatch):
    with pytest.raises(providers.ProviderConfigError):
        providers.resolve("gpt-vibes")
    with pytest.raises(providers.ProviderConfigError):
        providers.resolve(host="atlantis")
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.delenv("LACLAUGPT_QWENCLOUD_API_KEY", raising=False)
    with pytest.raises(providers.ProviderConfigError, match="credential"):
        providers.resolve("qwen_cloud")


def test_ollama_host_without_scheme_gains_one(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:11500")
    config = providers.resolve("ollama_local")
    assert config.base_url == "http://127.0.0.1:11500/v1"


def test_complete_sends_the_keyframe_and_records_provenance(monkeypatch, tmp_path):
    image = tmp_path / "frame.jpg"
    image.write_bytes(b"jpegbytes")
    captured: dict = {}

    class FakeResponse:
        def __init__(self) -> None:
            self.payload = {
                "choices": [{"message": {"content": " a description "}, "finish_reason": "stop"}]
            }

        def read(self) -> bytes:
            return json.dumps(self.payload).encode()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=None):
        captured["body"] = json.loads(request.data)
        captured["url"] = request.full_url
        return FakeResponse()

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    config = providers.resolve("qwen_cloud", api_key="k", vision_model="vision-model")
    text, provenance = providers.complete(config, system="sys", user="usr", images=(str(image),))
    assert text == "a description"
    parts = captured["body"]["messages"][1]["content"]
    assert parts[0]["type"] == "image_url"
    assert parts[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert parts[-1] == {"type": "text", "text": "usr"}
    assert captured["body"]["model"] == "vision-model"
    assert captured["body"]["enable_thinking"] is False
    assert provenance["modal"] == "image"


def test_complete_reports_failures_instead_of_returning_nothing(monkeypatch):
    class FakeResponse:
        def read(self) -> bytes:
            return json.dumps({"choices": [{"message": {"content": "   "}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(
        providers.urllib.request, "urlopen", lambda request, timeout=None: FakeResponse()
    )
    config = providers.resolve("ollama_local")
    with pytest.raises(providers.ProviderRequestError, match="empty completion"):
        providers.complete(config, system="s", user="u")


# --------------------------------------------------------------------------- step 1


def test_step_1_extracts_one_keyframe_and_keeps_the_mode_ledger(tmp_path):
    payload = step1_payload(tmp_path)
    assert payload["keyframe"]["requested_at_s"] == 1.0
    assert payload["keyframe"]["sha256"]
    assert payload["source"]["modes_present"][:2] == ["writing", "speech"]
    assert payload["transcript"]["text"].startswith("[  0.00s ->  3.00s]")
    assert (tmp_path / "keyframe.jpg").is_file()
    document = step_1_extract.render_readable(payload)
    assert "Budjetti ratkaisee." in document and "modes missing:" in document


def test_step_1_records_why_a_transcript_is_missing(tmp_path):
    material = shared.Material.from_dict(
        {
            "source_url": "https://example.org/post/2",
            "media_type": "text_only",
            "text": "Vain tekstiä.",
        }
    )
    payload = step_1_extract.preprocess(material, tmp_path)
    assert payload["transcript"]["backend"] == "unavailable"
    assert "speech" in payload["source"]["modes_missing"]
    assert payload["keyframe_path"] == ""


def test_step_1_can_refuse_cloud_asr(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"\x00")
    material = shared.Material.from_dict(
        {
            "source_url": "https://example.org/post/3",
            "media_path": str(media),
            "media_type": "video",
        }
    )
    payload = step_1_extract.preprocess(
        material,
        tmp_path,
        transcribe=lambda path: pytest.fail("must not transcribe"),
        allow_cloud_asr=False,
        extract_frame=fake_extract_frame,
    )
    assert payload["transcript"]["reason"] == "cloud ASR not authorised for this run"


def test_step_1_reports_a_failed_transcription_without_crashing(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"\x00")
    material = shared.Material.from_dict(
        {
            "source_url": "https://example.org/post/4",
            "media_path": str(media),
            "media_type": "video",
        }
    )

    def explode(path):
        raise RuntimeError("asr down")

    payload = step_1_extract.preprocess(
        material,
        tmp_path,
        transcribe=explode,
        extract_frame=fake_extract_frame,
    )
    assert payload["transcript"]["backend"] == "failed"
    assert payload["transcript"]["reason"] == "RuntimeError"


# --------------------------------------------------------------------------- steps 2 and 3


def test_step_2_skips_text_and_hosts_without_media(tmp_path):
    config = providers.resolve("ollama_local")
    payload = step1_payload(tmp_path, media_type="text_only", media=tmp_path / "none")
    text, meta = step_2_video.describe(payload, config, complete=FakeComplete())
    assert text is None and meta["reason"] == "not a video"

    laskin = providers.resolve(host="laskin")
    payload = step1_payload(tmp_path)
    text, meta = step_2_video.describe(payload, laskin, complete=FakeComplete())
    assert text is None and "does not run media" in meta["reason"]


def test_step_2_sends_the_keyframe_with_the_transcript(tmp_path):
    payload = step1_payload(tmp_path)
    fake = FakeComplete(["## description"])
    text, meta = step_2_video.describe(payload, providers.resolve("ollama_local"), complete=fake)
    assert text == "## description"
    assert meta["status"] == "ok" and meta["keyframe_supplied"] is True
    call = fake.calls[0]
    assert call["images"] and call["images"][0].endswith("keyframe.jpg")
    assert "TIMESTAMPED TRANSCRIPT" in call["user"]


def test_step_3_describes_only_the_frame_by_default(tmp_path):
    payload = step1_payload(tmp_path)
    fake = FakeComplete(["frame description"])
    text, meta = step_3_frame.describe(payload, providers.resolve("ollama_local"), complete=fake)
    assert text == "frame description"
    assert meta["video_context_supplied"] is False
    assert "CONTEXT FROM THE WHOLE-VIDEO DESCRIPTION" not in fake.calls[0]["user"]


def test_step_3_adds_video_context_only_when_asked(tmp_path):
    payload = step1_payload(tmp_path)
    fake = FakeComplete(["frame description"])
    _, meta = step_3_frame.describe(
        payload,
        providers.resolve("ollama_local"),
        video_context="A whole video reading",
        complete=fake,
    )
    assert meta["video_context_supplied"] is True
    assert "CONTEXT FROM THE WHOLE-VIDEO DESCRIPTION" in fake.calls[0]["user"]


def test_step_3_skips_when_there_is_no_image(tmp_path):
    material = shared.Material.from_dict(
        {"source_url": "https://example.org/post/5", "media_type": "text_only", "text": "x"}
    )
    payload = step_1_extract.preprocess(material, tmp_path)
    text, meta = step_3_frame.describe(
        payload, providers.resolve("ollama_local"), complete=FakeComplete()
    )
    assert text is None and meta["reason"] == "no image or keyframe available"


# --------------------------------------------------------------------------- step 4


def test_step_4_assembles_the_evidence_and_marks_context(tmp_path):
    payload = step1_payload(tmp_path)
    fake = FakeComplete(["analysis"])
    text, meta = step_4_semiotics.analyse(
        payload,
        providers.resolve("ollama_local"),
        video_description="VIDEO",
        frame_description="FRAME",
        context_block="RETRIEVED fact about Keskusta",
        complete=fake,
    )
    assert text == "analysis" and meta["context_supplied"] is True
    user = fake.calls[0]["user"]
    for expected in (
        "TIMESTAMPED TRANSCRIPT",
        "WHOLE-VIDEO DESCRIPTION",
        "SINGLE-FRAME DESCRIPTION",
    ):
        assert expected in user
    assert "RETRIEVED BACKGROUND CONTEXT" in user
    assert "not evidence of what this artefact says" in user


def test_step_4_refuses_to_analyse_nothing(tmp_path):
    material = shared.Material.from_dict(
        {"source_url": "https://example.org/post/6", "media_type": "text_only"}
    )
    payload = step_1_extract.preprocess(material, tmp_path)
    with pytest.raises(ValueError, match="no evidence to analyse"):
        step_4_semiotics.analyse(
            payload, providers.resolve("ollama_local"), complete=FakeComplete()
        )


def test_step_4_says_what_is_absent_instead_of_omitting_it(tmp_path):
    payload = step1_payload(tmp_path)
    fake = FakeComplete(["analysis"])
    step_4_semiotics.analyse(payload, providers.resolve("ollama_local"), complete=fake)
    user = fake.calls[0]["user"]
    assert "WHOLE-VIDEO DESCRIPTION (Step 2)\nNot produced" in user
    assert "SINGLE-FRAME DESCRIPTION (Step 3)\nNot produced" in user


# --------------------------------------------------------------------------- record contract


def test_the_published_schema_matches_the_validating_model():
    published = json.loads(record_module.SCHEMA_PATH.read_text(encoding="utf-8"))
    assert published == record_module.json_schema()


def test_record_validates_and_rejects_unknown_fields():
    parsed = record_module.parse_record(build_record())
    assert parsed.schema_version == "mm-minimal-1"
    assert parsed.analysis.signifiers[0].laclau_candidate == "empty"
    broken = build_record()
    broken["analysis"]["actors"][0]["mood"] = "sunny"
    with pytest.raises(ValueError):
        record_module.parse_record(broken)


def test_json_block_extraction_takes_the_last_fence():
    markdown = 'prose\n```json\n{"a": 1}\n```\nmore prose\n```json\n{"b": 2}\n```\n'
    assert record_module.extract_json_block(markdown) == '{"b": 2}'
    assert record_module.extract_json_block("no block here") is None


# --------------------------------------------------------------------------- normalisation


def test_normalisation_merges_case_and_spacing_but_not_different_names():
    canonical, merges = normalize.canonicalize(
        ["Keskusta", "keskusta", "Sanna  Marin", "Sanna Marin", "Marin", "Marina"]
    )
    assert "Keskusta" in canonical and canonical.count("Keskusta") == 1
    methods = {merge["raw"]: merge["method"] for merge in merges}
    assert methods["keskusta"] == "exact"
    # The two spellings of the same name collapse; the first spelling seen is canonical.
    assert canonical.count("Sanna  Marin") + canonical.count("Sanna Marin") == 1
    assert {"Sanna  Marin", "Sanna Marin"} & set(methods)
    # A one-letter surname difference is not a spelling variant: 0.909 < 0.93.
    assert "Marin" not in methods and "Marina" not in methods


def test_normalisation_keeps_a_known_canonical_label_from_an_earlier_run():
    canonical, merges = normalize.canonicalize(["Perussuomalaiset"], known=["perussuomalaiset"])
    assert canonical == ["perussuomalaiset"]
    assert merges[0]["method"] == "exact"


def test_normalisation_records_a_fuzzy_merge_with_its_score():
    canonical, merges = normalize.canonicalize(["Perussuomaliaset", "Perussuomalaiset"])
    assert canonical == ["Perussuomaliaset"]
    assert merges and merges[0]["method"] == "fuzzy" and merges[0]["score"] >= 0.9


# --------------------------------------------------------------------------- step 5


def test_step_5_validates_the_block_without_a_second_call(tmp_path):
    markdown = "prose\n```json\n" + json.dumps(build_record(), ensure_ascii=False) + "\n```"
    fake = FakeComplete(["must not be used"])
    payload = step1_payload(tmp_path)
    parsed, meta = step_5_store.to_record(
        markdown, payload, {}, providers.resolve("ollama_local"), complete=fake
    )
    assert fake.calls == [] and meta["converted"] is False
    assert parsed.source.source_url == "https://example.org/post/1"
    # Identity and keyframe come from Step 1, not from the model.
    assert parsed.source.project_id == "ai26"
    assert parsed.keyframe.sha256 == payload["keyframe"]["sha256"]
    assert parsed.provenance.schema_version == record_module.SCHEMA_VERSION


def test_step_5_converts_a_missing_block_with_one_bounded_call(tmp_path):
    payload = step1_payload(tmp_path)
    fake = FakeComplete([json.dumps(build_record(), ensure_ascii=False)])
    parsed, meta = step_5_store.to_record(
        "no structured block here", payload, {}, providers.resolve("ollama_local"), complete=fake
    )
    assert meta["converted"] is True and len(fake.calls) == 1
    assert "SCHEMA (authoritative" in fake.calls[0]["user"]
    assert parsed.source.source_url == "https://example.org/post/1"


def test_step_5_repairs_an_invalid_record_and_reports_the_failure(tmp_path):
    payload = step1_payload(tmp_path)
    invalid = build_record()
    invalid["analysis"]["actors"][0]["mood"] = "sunny"
    markdown = "prose\n```json\n" + json.dumps(invalid) + "\n```"
    fake = FakeComplete([json.dumps(build_record()), json.dumps(build_record())])
    parsed, meta = step_5_store.to_record(
        markdown, payload, {}, providers.resolve("ollama_local"), complete=fake
    )
    assert meta["converted"] is True
    assert parsed.analysis.actors[0].label == "Keskusta"

    failing = FakeComplete(["still not json", "still not json"])
    with pytest.raises(ValueError, match="structured output failed"):
        step_5_store.to_record(
            "no block", payload, {}, providers.resolve("ollama_local"), complete=failing
        )


def test_step_5_stores_the_record_in_sqlite_and_reads_labels_back(tmp_path, monkeypatch):
    monkeypatch.setenv("LACLAUGPT_SOCIAL_SEMIOTICS_STORAGE", "sqlite")
    monkeypatch.setenv("LACLAUGPT_SOCIAL_SEMIOTICS_SQLITE", str(tmp_path / "store.sqlite3"))
    monkeypatch.setenv("LACLAUGPT_SOCIAL_SEMIOTICS_OUT", str(tmp_path / "out"))
    parsed = record_module.parse_record(build_record())
    step_5_store.normalise_labels(parsed, known=[])
    target = step_5_store.store(parsed, "analysis text")
    assert target and Path(target).is_file()
    connection = sqlite3.connect(tmp_path / "store.sqlite3")
    rows = connection.execute(
        "SELECT payload_json FROM step_results WHERE step = 'minimal'"
    ).fetchall()
    connection.close()
    assert len(rows) == 1
    assert json.loads(rows[0][0])["source"]["source_url"] == "https://example.org/post/1"
    assert "Keskusta" in step_5_store.known_labels()


def test_step_5_marks_the_report_as_a_model_draft():
    parsed = record_module.parse_record(build_record())
    assert parsed.review.status == "model_draft"


# --------------------------------------------------------------------------- runner


def test_run_processes_a_video_record_end_to_end(tmp_path, monkeypatch):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"\x00")
    material = shared.Material.from_dict(
        {
            "source_url": "https://example.org/post/1",
            "project_id": "ai26",
            "text": "Budjetti ratkaisee.",
            "media_path": str(media),
            "media_type": "video",
        }
    )
    fake = FakeComplete(
        [
            "video description",
            "frame description",
            "analysis\n```json\n" + json.dumps(build_record(), ensure_ascii=False) + "\n```",
        ]
    )
    result = run.process(
        material,
        providers.resolve("ollama_local"),
        tmp_path / "out",
        transcribe=lambda path: {"text": "[ 0.00s] Budjetti ratkaisee.", "backend": "fake"},
        extract_frame=fake_extract_frame,
        complete=fake,
        store_results=False,
    )
    assert result.status == "completed"
    folder = Path(result.folder)
    for name in (
        "step_1_preprocess.md",
        "step_1_payload.json",
        "step_2_video.md",
        "step_3_frame.md",
        "step_4_semiotics.md",
        "step_5_record.json",
        "run.json",
    ):
        assert (folder / name).is_file(), name
    assert (
        json.loads((folder / "step_5_record.json").read_text())["schema_version"] == "mm-minimal-1"
    )


def test_run_skips_multimedia_posts_on_a_host_that_does_not_process_them(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"\x00")
    material = shared.Material.from_dict(
        {
            "source_url": "https://example.org/post/9",
            "project_id": "ai26",
            "media_path": str(media),
            "media_type": "video",
        }
    )
    result = run.process(
        material, providers.resolve(host="laskin"), tmp_path, complete=FakeComplete()
    )
    assert result.status == "skipped" and "multimedia" in result.reason
    assert not (tmp_path / material.key).exists()


def test_run_refuses_to_send_ep24_to_a_cloud_provider(tmp_path):
    material = shared.Material.from_dict(
        {
            "source_url": "local://rec/1",
            "project_id": "EP24",
            "media_type": "text_only",
            "text": "x",
        }
    )
    result = run.process(
        material,
        providers.resolve("qwen_cloud", api_key="k"),
        tmp_path,
        complete=FakeComplete(),
    )
    assert result.status == "skipped" and "local-only" in result.reason


def test_run_dry_run_writes_nothing(tmp_path, capsys):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"\x00")
    records = tmp_path / "records.jsonl"
    records.write_text(
        json.dumps(
            {
                "source_url": "https://example.org/post/1",
                "project_id": "ai26",
                "media_path": str(media),
                "media_type": "video",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    exit_code = run.main(["--input", str(records), "--dry-run", "--out", str(tmp_path / "out")])
    assert exit_code == 0
    assert "nothing was written" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_run_context_block_reads_a_fixture_and_is_optional(tmp_path):
    fixture = tmp_path / "facts.json"
    fixture.write_text(
        json.dumps(
            [
                {
                    "label": "eduskuntavaalit",
                    "claim": "Parliamentary elections are held every four years in Finland.",
                    "source_url": "https://example.org/facts/1",
                    "authority": "public record",
                    "retrieved_at": "2026-12-01",
                }
            ]
        ),
        encoding="utf-8",
    )
    block = run._context_block(
        None, metadata={"hashtags": ["#eduskuntavaalit"]}, fixture_path=str(fixture)
    )
    assert "Parliamentary elections" in block
    assert run._context_block(None) == ""


def test_run_requires_a_source_url(capsys):
    with pytest.raises(SystemExit):
        run.main(["--dry-run"])
