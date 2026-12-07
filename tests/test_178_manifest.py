from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "prepare_tiktok_manifest", ROOT / "tools" / "prepare_tiktok_manifest.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def record(url="https://www.tiktok.com/@minjakoskela/video/1", refs=None):
    return {
        "source_url": url,
        "project_id": "ai26",
        "collection_id": "ai26_tiktok_multimodal_test",
        "source": {"platform": "tiktok"},
        "content": {"media_references": refs or []},
    }


def test_select_keeps_only_video_records_and_respects_limit():
    records = [
        record(refs=[{"kind": "image", "object_ref": "images/1.jpg"}]),
        record(
            url="https://www.tiktok.com/@a/video/1",
            refs=[{"kind": "video", "object_ref": "s3://bucket/1.mp4"}],
        ),
        record(
            url="https://www.tiktok.com/@b/video/2",
            refs=[{"kind": "video", "object_ref": "s3://bucket/2.mp4"}],
        ),
    ]
    selected = MODULE.select(records, 1)
    assert len(selected) == 1
    assert selected[0][0]["source_url"].endswith("/video/1")
    assert selected[0][1] == "s3://bucket/1.mp4"


def test_select_refuses_when_no_video_exists():
    with pytest.raises(ValueError, match="no AI26 TikTok record"):
        MODULE.select([record(refs=[{"kind": "image", "object_ref": "x.jpg"}])], 3)


def test_build_manifest_downloads_and_probes_each_video(tmp_path):
    path = tmp_path / "video.mp4"
    path.write_bytes(b"fake-video")
    fetched = []

    def fetch(reference):
        fetched.append(reference)
        return path

    manifest, report = MODULE.build_manifest(
        [(record(), "s3://bucket/1.mp4")], fetch=fetch, probe=lambda _: 4.2
    )
    assert manifest == {record()["source_url"]: str(path)}
    assert fetched == ["s3://bucket/1.mp4"]
    assert report[0]["duration_seconds"] == 4.2
    assert report[0]["bytes"] == len(b"fake-video")


def test_build_manifest_fails_closed_when_fetch_fails():
    with pytest.raises(RuntimeError, match="could not be materialized"):
        MODULE.build_manifest(
            [(record(), "s3://bucket/missing.mp4")], fetch=lambda _: None, probe=lambda _: 1
        )


def test_write_private_sets_mode_and_writes_json(tmp_path):
    target = tmp_path / "manifest.json"
    MODULE.write_private(target, {"a": "b"})
    assert json.loads(target.read_text()) == {"a": "b"}
    assert target.stat().st_mode & 0o777 == 0o600
