import json
import shutil
import subprocess

import pytest

from multimodality import minimal
from multimodality.minimal_output import match
from multimodality.qwencloud import QwenCloudError
from multimodality.step_1_preprocess import preprocess_one
from multimodality.step_2_video_analysis import analyze_video
from multimodality.step_3_frame_analysis import analyze_frame
from multimodality.step_4_social_semiotics import synthesize
from multimodality.step_5_postprocess import postprocess


@pytest.fixture(autouse=True)
def local(monkeypatch):
    monkeypatch.setenv("MSS_PROFILE", "roihu")


def empty():
    return {
        key: []
        for key in [
            "actors",
            "actions",
            "entities",
            "signs",
            "affects",
            "topics",
            "limitations",
        ]
    }


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires ffmpeg")
def test_video(tmp_path):
    video = tmp_path / "test.mp4"
    out = tmp_path / "preprocessed.md"

    def clip(duration):
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=red:s=64x64:d={duration}",
                "-c:v",
                "mpeg4",
                str(video),
            ],
            check=True,
        )

    clip(2)
    for _ in range(2):
        result = preprocess_one(
            tmp_path,
            output=out,
            transcribe=lambda p: {"transcripts": "test transcript"},
        )
        assert result["frame"] and len(list(tmp_path.glob("*.jpg"))) == 1
    assert "test transcript" in out.read_text()
    assert "timeline" == analyze_video(video, analyser=lambda *a, **k: "timeline")
    frame = analyze_frame(
        result["frame"],
        timestamp="00:01",
        metadata={"secret": "unrelated"},
        analyser=lambda p, **kw: kw["user_prompt"],
    )
    assert "00:01" in frame and "secret" not in frame
    report = synthesize(
        transcript="speech",
        frame_analyses=[frame],
        video_analysis="timeline",
        background_context="retrieved",
        analyser=lambda s, u, **kw: u,
    )
    assert all(v in report for v in ("speech", "timeline", "00:01", "retrieved"))
    structured = postprocess(report, analyser=lambda *a, **k: json.dumps(empty()))
    assert structured["analysis"] == report
    clip(0.3)
    assert preprocess_one(tmp_path, output=out, transcribe=None)["frame"] is None
    assert not list(tmp_path.glob("*.jpg"))


def test_output(monkeypatch, tmp_path):
    aliases = tmp_path / "aliases.json"
    aliases.write_text('{"European Parliament":"eu"}')
    monkeypatch.setenv("MSS_ALIASES", str(aliases))
    data = empty()
    data["actors"] = [
        {
            "actor_id": "a",
            "actor_type": "institution",
            "label": "European Parliamen",
            "evidence": ["speaker"],
        }
    ]

    def extract():
        return postprocess("speaker", analyser=lambda *a, **k: json.dumps(data))

    assert extract()["matches"]["European Parliamen"]["review"]
    assert match("EU", {"eu": "E"})["id"] == "E"
    assert match("EU", {"eu": "E", "EU": "X"}) is None
    data["actions"] = [
        {
            "action_id": "x",
            "actor_id": "missing",
            "predicate": "spoke",
            "evidence": ["speaker"],
        }
    ]
    with pytest.raises(QwenCloudError):
        extract()
    data["actions"][0].update(actor_id="a", evidence=["invented"])
    with pytest.raises(QwenCloudError):
        extract()
    with pytest.raises(QwenCloudError):
        postprocess("test", analyser=lambda *a, **k: "bad")


def test_gates(tmp_path, monkeypatch):
    monkeypatch.setenv("MSS_PROFILE", "laskin")
    (tmp_path / "sample.png").touch()
    assert minimal.blocked(tmp_path)
    assert preprocess_one(tmp_path, output=tmp_path / "preprocessed.md")["skipped"]
    monkeypatch.setenv("MSS_PROFILE", "noopunk")
    monkeypatch.delenv("MSS_CLOUD_APPROVED", raising=False)
    assert minimal.blocked(tmp_path)
    (tmp_path / "metadata.json").write_text('{"cloud_approved":true,"method":"mobile"}')
    assert minimal.blocked(tmp_path)
    with pytest.raises(QwenCloudError):
        synthesize(main_text="test")


def test_routes(monkeypatch, tmp_path):
    requests = pytest.importorskip("requests")

    calls = []

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "message": {"content": "text"},
                "choices": [{"message": {"content": "video"}}],
            }

    def post(self, url, **kw):
        calls.append((url, kw["json"]))
        return Reply()

    monkeypatch.setattr(requests.Session, "post", post)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"test")
    assert analyze_video(video) == "video"
    assert calls[-1][0].startswith("http://127.0.0.1:8000/")
    assert calls[-1][1]["messages"][1]["content"][1]["type"] == "video_url"
    assert synthesize(main_text="test") == "text"
    assert calls[-1][0].startswith("http://127.0.0.1:11434/")
    monkeypatch.setenv("MSS_PROFILE", "ollama-cloud")
    monkeypatch.setenv("MSS_CLOUD_APPROVED", "1")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake")
    assert synthesize(main_text="test") == "text"
    assert calls[-1][0] == "https://ollama.com/api/chat"
    monkeypatch.setenv("MSS_PROFILE", "noopunk")
    assert (
        minimal.complete(3, lambda *a, **k: k["model"], "s", "u", media=video)
        == minimal.MODELS["qwen"]
    )


def test_storage(monkeypatch):
    mongo = pytest.importorskip("mongomock")
    pymongo = pytest.importorskip("pymongo")
    from multimodality.storage import MongoStore

    monkeypatch.setattr(pymongo, "MongoClient", mongo.MongoClient)
    store = MongoStore("mongodb://localhost", "test")
    data = postprocess("example", analyser=lambda *a, **k: json.dumps(empty()))
    for _ in range(2):
        store.save("5", "test", {"structured": data}, "example")
    assert store.load("5", "test")["structured"] == data
    assert store.db.social_semiotics_5.count_documents({}) == 1
