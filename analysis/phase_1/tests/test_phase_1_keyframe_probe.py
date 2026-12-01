"""The default keyframe probe must not lie about the frame it produced (#675).

Three failures are quiet and permanent, so each gets a test:

* a missing ffmpeg reported as "this source has no keyframe", which turns a media corpus into a text corpus
  without anyone noticing;
* a first frame described as the item — a title card is not the item;
* a path returned for a file that was never written.

The tests use a **fake ffmpeg on PATH** rather than this machine's binary, which may be absent or broken.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from social_semiotics.media import ffmpeg_available, keyframe_probe, video_duration  # noqa: E402


def fake_binaries(directory: Path, *, duration: float = 10.0) -> Path:
    """A PATH directory whose ffprobe reports `duration` and whose ffmpeg writes a frame."""
    directory.mkdir(parents=True, exist_ok=True)
    probe = directory / "ffprobe"
    probe.write_text(
        f'#!/bin/sh\necho \'{{"format": {{"duration": "{duration}"}}}}\'\n', encoding="utf-8"
    )
    frame = directory / "ffmpeg"
    frame.write_text(
        "#!/bin/sh\n"
        "# argv ends with -y <path>; write the frame the caller asked for\n"
        "for last; do :; done\n"
        'printf "jpeg-bytes" > "$last"\n'
        'printf "%s\\n" "$@" > "$(dirname "$last")/argv.txt"\n',
        encoding="utf-8",
    )
    for script in (probe, frame):
        script.chmod(0o755)
    return directory


def test_without_the_tool_the_probe_says_so_instead_of_inventing_a_frame(tmp_path, monkeypatch):
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))

    assert ffmpeg_available() is False
    assert keyframe_probe(tmp_path / "frames")(str(tmp_path / "clip.mp4")) == ""


def test_a_keyframe_is_written_where_the_caller_asked(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{fake_binaries(tmp_path / 'bin')}:{os.environ['PATH']}")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"the probe only needs a path that exists")

    extracted = keyframe_probe(tmp_path / "frames")(str(video))

    assert Path(extracted).is_file()
    assert Path(extracted).parent == tmp_path / "frames"
    assert Path(extracted).read_bytes() == b"jpeg-bytes"


def test_the_frame_is_taken_at_the_midpoint_of_a_ten_second_clip(tmp_path, monkeypatch):
    """`-ss` must be about half the duration: a first frame is a title card, not the item."""
    monkeypatch.setenv(
        "PATH", f"{fake_binaries(tmp_path / 'bin', duration=10.0)}:{os.environ['PATH']}"
    )
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")

    keyframe_probe(tmp_path / "frames")(str(video))

    argv = (tmp_path / "frames" / "argv.txt").read_text(encoding="utf-8").split("\n")
    assert "-ss" in argv
    assert float(argv[argv.index("-ss") + 1]) == 5.0


def test_the_duration_comes_from_ffprobe(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "PATH", f"{fake_binaries(tmp_path / 'bin', duration=42.5)}:{os.environ['PATH']}"
    )
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")

    assert video_duration(video) == 42.5


def test_a_missing_video_file_is_not_a_toolchain_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{fake_binaries(tmp_path / 'bin')}:{os.environ['PATH']}")

    assert keyframe_probe(tmp_path / "frames")(str(tmp_path / "absent.mp4")) == ""


def test_a_broken_ffmpeg_does_not_raise_out_of_the_probe(tmp_path, monkeypatch):
    """A batch must not die because one host's ffmpeg build is broken: the step records `has_keyframe: false`."""
    broken = tmp_path / "broken-bin"
    broken.mkdir()
    (broken / "ffprobe").write_text(
        '#!/bin/sh\necho \'{"format": {"duration": "10"}}\'\n', encoding="utf-8"
    )
    (broken / "ffmpeg").write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    for script in broken.iterdir():
        script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{broken}:{os.environ['PATH']}")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")

    assert keyframe_probe(tmp_path / "frames")(str(video)) == ""


def test_same_named_videos_keep_independent_frames(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{fake_binaries(tmp_path / 'bin')}:{os.environ['PATH']}")
    extract = keyframe_probe(tmp_path / "frames")
    paths = []
    for folder in ("first", "second"):
        video = tmp_path / folder / "clip.mp4"
        video.parent.mkdir()
        video.write_bytes(b"video")
        paths.append(Path(extract(str(video))))
    assert paths[0] != paths[1]
    assert all(path.read_bytes() == b"jpeg-bytes" for path in paths)
