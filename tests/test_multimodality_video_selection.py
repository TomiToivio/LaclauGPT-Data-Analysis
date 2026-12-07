"""Offline tests for the read-only video sample selector (umbrella #178).

No MongoDB and no media: the collection is a list of dicts and ``probe_video`` is patched, so the
tests pin the *selection rules* rather than the host's storage state.
"""

from pathlib import Path

import pytest
from multimodality import select_video_sample as selector


def record(
    url: str,
    *,
    project: str = "ai26",
    platform: str = "tiktok",
    refs=None,
    created: str = "2026-12-01T00:00:00Z",
    author: str = "minjakoskela",
) -> dict:
    content: dict = {"text": "sample post"}
    if refs is not None:
        content["media_references"] = refs
    return {
        "source_url": url,
        "project_id": project,
        "source": {"platform": platform, "author": author, "created_at": created},
        "content": content,
    }


def video_ref(path: Path | None = None, *, archived: bool = True) -> dict:
    return {
        "kind": "video",
        "media_type": "",
        "url": "https://signed.example/video?expires=1",
        "media_index": 0,
        "local_ref": str(path) if (archived and path) else "",
        "object_ref": "",
        "checksum": "sha256:abc" if (archived and path) else "",
        "metadata": {},
    }


@pytest.fixture()
def video_file(tmp_path: Path) -> Path:
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    return path


@pytest.fixture(autouse=True)
def fake_ffprobe(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every existing file that says 'clip' is a valid video; anything else is unreadable."""

    def probe(path: Path) -> str | None:
        if not path.is_file():
            return "media_missing"
        return None if "clip" in path.name else "media_unreadable"

    monkeypatch.setattr(selector, "probe_video", probe)


def test_eligible_requires_project_platform_and_archived_bytes(video_file: Path):
    records = [
        record("https://www.tiktok.com/@minjakoskela/video/1", refs=[video_ref(video_file)]),
        record(
            "https://www.tiktok.com/@minjakoskela/video/2",
            project="fi27",
            refs=[video_ref(video_file)],
        ),
        record("https://example.org/post/3", platform="rss", refs=[video_ref(video_file)]),
    ]
    summary = selector.select(records, project="ai26", limit=5)
    assert [item["source_url"] for item in summary["selected"]] == [
        "https://www.tiktok.com/@minjakoskela/video/1"
    ]
    assert summary["counts"]["wrong_project"] == 1
    assert summary["counts"]["wrong_platform"] == 1


def test_thumbnail_and_signed_url_only_are_not_video_samples():
    records = [
        record(
            "https://www.tiktok.com/@a/video/1",
            refs=[
                {
                    "kind": "thumbnail",
                    "media_type": "",
                    "url": "https://cdn.example/thumb.jpg",
                    "local_ref": "",
                    "object_ref": "",
                    "checksum": "",
                }
            ],
        ),
        # The state of the real AI26 corpus: a declared video whose bytes were never archived.
        record("https://www.tiktok.com/@a/video/2", refs=[video_ref(None, archived=False)]),
    ]
    summary = selector.select(records, project="ai26", limit=5)
    assert summary["selected"] == []
    assert summary["counts"]["no_video_attachment"] == 1
    assert summary["counts"]["media_not_archived"] == 1


def test_unreadable_media_is_counted_not_selected(tmp_path: Path):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    summary = selector.select(
        [record("https://www.tiktok.com/@a/video/3", refs=[video_ref(broken)])],
        project="ai26",
        limit=5,
    )
    assert summary["selected"] == []
    assert summary["counts"]["media_unreadable"] == 1


def test_limit_is_respected_and_newest_first(video_file: Path):
    records = [
        record(
            f"https://www.tiktok.com/@a/video/{n}",
            refs=[video_ref(video_file)],
            created=f"2026-12-0{n}T00:00:00Z",
        )
        for n in range(1, 5)
    ]
    summary = selector.select(records, project="ai26", limit=2)
    assert [item["source_url"] for item in summary["selected"]] == [
        "https://www.tiktok.com/@a/video/4",
        "https://www.tiktok.com/@a/video/3",
    ]
    assert summary["candidates"] == 4


def test_relative_media_ref_is_resolved_against_media_root(tmp_path: Path):
    root = tmp_path / "archive"
    root.mkdir()
    clip = root / "clip.mp4"
    clip.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    ref = video_ref(None, archived=False)
    ref["object_ref"] = "clip.mp4"
    summary = selector.select(
        [record("https://www.tiktok.com/@a/video/5", refs=[ref])],
        project="ai26",
        limit=1,
        media_root=root,
    )
    assert summary["selected"][0]["media_path"] == str(clip.resolve())


def test_requested_url_that_is_not_eligible_is_reported(video_file: Path):
    records = [record("https://www.tiktok.com/@a/video/6", refs=[video_ref(video_file)])]
    summary = selector.select(
        records,
        project="ai26",
        limit=5,
        source_urls=["https://www.tiktok.com/@a/video/999"],
    )
    assert summary["selected"] == []
    assert summary["missing_requested_urls"] == ["https://www.tiktok.com/@a/video/999"]


def test_main_fails_closed_and_writes_a_private_manifest(tmp_path, monkeypatch, video_file: Path):
    records = [record("https://www.tiktok.com/@a/video/7", refs=[video_ref(video_file)])]
    monkeypatch.setattr(selector, "query", lambda collection, urls: iter(records))
    manifest = tmp_path / "approved.json"

    assert selector.main(["--project", "ai26", "--limit", "1", "--output", str(manifest)]) == 0
    assert manifest.stat().st_mode & 0o777 == 0o600
    assert manifest.read_text(encoding="utf-8").strip().startswith("{")

    monkeypatch.setattr(selector, "query", lambda collection, urls: iter([]))
    assert selector.main(["--project", "ai26", "--limit", "1", "--json"]) == 2

    monkeypatch.setattr(selector, "query", lambda collection, urls: iter(records))
    assert (
        selector.main(
            [
                "--project",
                "ai26",
                "--limit",
                "1",
                "--source-url",
                "https://www.tiktok.com/@a/video/999",
            ]
        )
        == 3
    )
