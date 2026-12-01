"""Media probes and the command-line run must be honest about what happened (#675).

Two things are easy to get wrong and impossible to notice later:

* a missing or broken ffmpeg reported as "this source has no keyframe", which silently turns a media corpus
  into a text corpus;
* a CLI that prints a summary of work the database does not contain.

So these tests use a **fake ffmpeg on PATH** — a shell script that records its arguments and writes the file
it was asked for — instead of depending on the real binary this machine may or may not have working.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from social_semiotics import Phase1Store, SourceItem, cli  # noqa: E402  # noqa: E402
from social_semiotics.media import (  # noqa: E402
    ffmpeg_available,
    keyframe_probe,
    video_duration,
    whisper_available,
)

LONG_ANALYSIS = (
    "The item reports a parliamentary debate about artificial intelligence.\n\n"
    "Actors: two ministers at a lectern.\n\n"
    "Claims: automation changes the labour market."
)


def fake_binaries(directory: Path) -> Path:
    """A PATH directory whose ffprobe reports 10 seconds and whose ffmpeg writes a frame."""
    directory.mkdir(parents=True, exist_ok=True)
    probe = directory / "ffprobe"
    probe.write_text('#!/bin/sh\necho \'{"format": {"duration": "10.0"}}\'\n', encoding="utf-8")
    frame = directory / "ffmpeg"
    frame.write_text(
        "#!/bin/sh\n"
        "# the output path is the last argument, after -y\n"
        "for last; do :; done\n"
        'printf "jpeg-bytes" > "$last"\n',
        encoding="utf-8",
    )
    for script in (probe, frame):
        script.chmod(0o755)
    return directory


def test_without_ffmpeg_the_probe_says_so_rather_than_inventing_a_frame(
    tmp_path: Path, monkeypatch
):
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))

    assert ffmpeg_available() is False
    assert keyframe_probe(tmp_path / "frames")(str(tmp_path / "clip.mp4")) == ""


def test_a_keyframe_is_extracted_at_the_midpoint(tmp_path: Path, monkeypatch):
    binaries = fake_binaries(tmp_path / "bin")
    monkeypatch.setenv("PATH", f"{binaries}:{tmp_path / 'empty'}")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"not really a video, but the probe only needs the path")

    extracted = keyframe_probe(tmp_path / "frames")(str(video))

    assert extracted, "the fake ffmpeg writes the frame it is told to write"
    assert Path(extracted).is_file()
    assert Path(extracted).parent == tmp_path / "frames"
    assert Path(extracted).read_bytes() == b"jpeg-bytes"


def test_the_duration_comes_from_ffprobe(tmp_path: Path, monkeypatch):
    binaries = fake_binaries(tmp_path / "bin")
    monkeypatch.setenv("PATH", str(binaries))
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")

    assert video_duration(video) == 10.0


def test_a_missing_video_file_is_not_a_toolchain_failure(tmp_path: Path, monkeypatch):
    binaries = fake_binaries(tmp_path / "bin")
    monkeypatch.setenv("PATH", str(binaries))

    assert keyframe_probe(tmp_path / "frames")(str(tmp_path / "absent.mp4")) == ""


def test_whisper_is_optional(monkeypatch):
    monkeypatch.setenv("PATH", "/nonexistent")
    assert whisper_available() is False


# --------------------------------------------------------------------------------------------- the CLI


def analysis_stub_script(path: Path) -> Path:
    """A stand-in model: ignores stdin and prints a long, well-formed analysis."""
    script = path / "model.py"
    script.write_text(
        f"import sys\nsys.stdin.read()\nprint({LONG_ANALYSIS!r})\n",
        encoding="utf-8",
    )
    return script


def test_the_cli_runs_and_reports_the_persisted_steps(tmp_path: Path, capsys):
    source = tmp_path / "item.json"
    source.write_text(
        json.dumps(
            {"source_id": "urn:1", "project_id": "ai26", "text": "Tekoälystä keskustellaan."}
        ),
        encoding="utf-8",
    )
    script = analysis_stub_script(tmp_path)

    exit_code = cli.main(
        [
            "--db",
            str(tmp_path / "p1.sqlite3"),
            "--source-json",
            str(source),
            "--analyze-command",
            f"{sys.executable} {script}",
            "--no-media",
        ]
    )

    summary = json.loads(capsys.readouterr().out)[0]
    assert exit_code == 0
    assert summary["source_id"] == "urn:1"
    assert {step["step"]: step["status"] for step in summary["steps"]} == {
        "preprocess": "done",
        "multimodal_analysis": "skipped",
        "video_analysis": "skipped",
        "social_semiotics": "done",
        "postprocess": "done",
    }
    assert summary["analysis_characters"] > 0


def test_the_cli_summary_matches_the_database(tmp_path: Path, capsys):
    """A summary that is not in the database would be a report of work that did not happen."""
    source = tmp_path / "item.json"
    item = {"source_id": "urn:2", "project_id": "ep24", "text": "A sentence about a policy debate."}
    source.write_text(json.dumps(item), encoding="utf-8")
    script = analysis_stub_script(tmp_path)
    database = tmp_path / "p1.sqlite3"
    args = [
        "--db",
        str(database),
        "--source-json",
        str(source),
        "--analyze-command",
        f"{sys.executable} {script}",
        "--no-media",
    ]

    cli.main(args)
    capsys.readouterr()
    cli.main(args)  # second run: everything is already done
    summary = json.loads(capsys.readouterr().out)[0]

    stored = Phase1Store(database).results(SourceItem(**item))
    assert [step.step for step in stored.steps] == [step["step"] for step in summary["steps"]]
    assert stored.analysis == LONG_ANALYSIS


def test_a_failing_model_command_is_a_failed_step_not_an_empty_analysis(tmp_path: Path, capsys):
    source = tmp_path / "item.json"
    source.write_text(
        json.dumps({"source_id": "urn:3", "project_id": "ai26", "text": "Text."}), encoding="utf-8"
    )

    exit_code = cli.main(
        [
            "--db",
            str(tmp_path / "p1.sqlite3"),
            "--source-json",
            str(source),
            "--analyze-command",
            "false",
            "--no-media",
        ]
    )

    summary = json.loads(capsys.readouterr().out)[0]
    assert exit_code == 1
    assert summary["failed"] == ["social_semiotics"]
    failed = next(step for step in summary["steps"] if step["step"] == "social_semiotics")
    assert "exited 1" in failed["error"]
