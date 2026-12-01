"""A report must show which media actually reached the model (#675).

The historical run in this repository reported visual findings for video cases whose "keyframe" was an
unrelated still. Nothing in the report revealed it; the correction was found by reading the harness. So the
harness now records a digest of every file that entered the pipeline, and these tests pin that record:

* a case with no ffmpeg says `keyframe=none` rather than implying it looked at a frame;
* a case with a frame records the file's real sha256 and size;
* a synthetic transcript is labelled synthetic, because a transcript the model "heard" is otherwise
  indistinguishable from one the harness typed in.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import model_outputs  # noqa: E402

ANALYSIS = (
    "The item reports a policy proposal and the disagreement around it.\n\n"
    "Actors: a government proposing a law, an opposition calling oversight thin, a minister invoking "
    "competitiveness.\n\n"
    "Claims: the proposal is justified by competitiveness; critics demand an independent authority."
)


class StubModel:
    def __call__(self, prompt: str, media: str) -> str:
        return ANALYSIS


def fake_binaries(directory: Path, *, duration: float = 10.0) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "ffprobe").write_text(
        f'#!/bin/sh\necho \'{{"format": {{"duration": "{duration}"}}}}\'\n', encoding="utf-8"
    )
    # The frame's *content* names the clip it was taken from. Filenames are not evidence — the probe names
    # frames with a temporary name so a concurrent extraction cannot clobber one — but the bytes of the frame
    # say which video they came out of.
    (directory / "ffmpeg").write_text(
        "#!/bin/sh\n"
        'prev=""\n'
        "for arg; do\n"
        '  if [ "$prev" = "-i" ]; then src="$arg"; fi\n'
        '  prev="$arg"\n'
        "done\n"
        "for last; do :; done\n"
        'printf "frame-of:%s" "$src" > "$last"\n',
        encoding="utf-8",
    )
    for script in directory.iterdir():
        script.chmod(0o755)
    return directory


def test_provenance_of_a_missing_file_is_none(tmp_path):
    assert model_outputs.provenance(None) is None
    assert model_outputs.provenance(tmp_path / "absent.jpg") is None


def test_provenance_records_the_digest_of_what_exists(tmp_path):
    file = tmp_path / "frame.jpg"
    file.write_bytes(b"jpeg-bytes")

    record = model_outputs.provenance(file)

    assert record == {
        "name": "frame.jpg",
        "bytes": 10,
        "sha256": hashlib.sha256(b"jpeg-bytes").hexdigest(),
    }


def test_a_video_case_without_ffmpeg_reports_no_keyframe(tmp_path, monkeypatch):
    """No binary must read as `none`, never as silent success."""
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setattr(
        model_outputs, "make_video", lambda directory, audio: _fake_clip(directory, audio)
    )

    case = model_outputs.run_case("video", tmp_path, StubModel())

    assert case["provenance"]["keyframe"] is None
    assert case["steps"]["multimodal_analysis"] == "skipped"
    assert "keyframe=none" in model_outputs.render(
        {
            "generated_at": "now",
            "model": "stub",
            "endpoint_host": "localhost",
            "prompt_digest": "x",
            "cases": [case],
        }
    )


def test_a_video_case_with_a_frame_records_that_frame(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{fake_binaries(tmp_path / 'bin')}:{os.environ['PATH']}")
    monkeypatch.setattr(
        model_outputs, "make_video", lambda directory, audio: _fake_clip(directory, audio)
    )

    case = model_outputs.run_case("video", tmp_path, StubModel())

    keyframe = case["provenance"]["keyframe"]
    assert keyframe is not None
    frame_file = next((tmp_path / "frames").glob("*.jpg"))
    clip_path = str(_fake_clip_path(tmp_path, audio=True))
    assert frame_file.read_text(encoding="utf-8") == f"frame-of:{clip_path}", (
        "the frame must be extracted from this case's own clip"
    )
    assert keyframe["sha256"] == hashlib.sha256(frame_file.read_bytes()).hexdigest()
    assert case["provenance"]["transcript"] == {"synthetic": True, "characters": len(_TRANSCRIPT)}


def test_a_silent_clip_records_no_transcript(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{fake_binaries(tmp_path / 'bin')}:{os.environ['PATH']}")
    monkeypatch.setattr(
        model_outputs, "make_video", lambda directory, audio: _fake_clip(directory, audio)
    )

    case = model_outputs.run_case("silent_video", tmp_path, StubModel())

    assert case["provenance"]["transcript"] == {"synthetic": False, "characters": 0}


_TRANSCRIPT = (
    "Puhuja: tekoälystä pitää säätää laki, joka suojaa perusoikeudet. (synthetic transcript)"
)


def _fake_clip_path(directory: Path, *, audio: bool) -> Path:
    """Where `_fake_clip` put the clip, without writing it again."""
    return directory / ("clip_with_audio.mp4" if audio else "clip_silent.mp4")


def _fake_clip(directory: Path, audio: bool) -> Path:
    """A stand-in for `make_video`, so the test does not need a working encoder."""
    directory.mkdir(parents=True, exist_ok=True)
    clip = directory / ("clip_with_audio.mp4" if audio else "clip_silent.mp4")
    clip.write_bytes(b"clip-bytes")
    return clip
