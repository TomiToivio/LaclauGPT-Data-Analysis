"""Run phase 1 from the shell, and see what was actually persisted (#675).

    python -m social_semiotics.cli --db phase1.sqlite3 --source-json item.json \
        --analyze-command "ollama run gemma4:e4b"

`--source-json` is either one `SourceItem` object or a list of them. The analysis model is a **command**:
phase 1 pipes the prompt to its stdin and reads the answer from its stdout. That keeps the package free of
any provider library — Ollama, a cluster job, a script that echoes a fixture — and makes the same CLI usable
for a real run and for a test.

Output is a JSON summary per source: each step's status, its reason or error, and the analysis length. It is
the same data that is in the database, so a reader can check that a run persisted what it claims.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from .media import keyframe_probe, whisper_transcript_probe
from .models import SourceItem
from .pipeline import run_phase_1
from .store import Phase1Store


def command_analyzer(command: str):
    """Turn a shell command into the `analyze(prompt, media)` callable phase 1 expects.

    The prompt goes to stdin; the answer comes from stdout. A non-zero exit raises, which the pipeline
    records as a failed step rather than an empty analysis — the difference matters, because an empty
    analysis silently truncates the corpus while a failure stops at the right place.
    """

    def analyze(prompt: str, media: str) -> str:
        completed = subprocess.run(
            command,
            shell=True,
            input=f"{prompt}\n\n{media}",
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"analysis command exited {completed.returncode}: {completed.stderr[:300]}"
            )
        return completed.stdout

    return analyze


def summarize(result) -> dict:
    """The JSON a caller sees: what each step did, and why when it did not run."""
    return {
        "source_id": result.source_id,
        "project_id": result.project_id,
        "steps": [
            {
                "step": step.step,
                "status": step.status.value,
                "reason": step.reason,
                "error": step.error,
            }
            for step in result.steps
        ],
        "analysis_characters": len(result.analysis),
        "failed": [step.step for step in result.failed],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run phase 1 over local source items (#675)")
    parser.add_argument("--db", required=True, type=Path, help="SQLite file for the step results")
    parser.add_argument(
        "--source-json", required=True, type=Path, help="one SourceItem or a list of them, as JSON"
    )
    parser.add_argument(
        "--analyze-command", required=True, help="shell command: prompt on stdin, answer on stdout"
    )
    parser.add_argument(
        "--keyframes",
        type=Path,
        default=None,
        help="directory for extracted keyframes (default: beside the database)",
    )
    parser.add_argument(
        "--no-media",
        action="store_true",
        help="do not probe ffmpeg/whisper at all, even when they are installed",
    )
    args = parser.parse_args(argv)

    payload = json.loads(args.source_json.read_text(encoding="utf-8"))
    items = (
        [SourceItem(**row) for row in payload]
        if isinstance(payload, list)
        else [SourceItem(**payload)]
    )
    store = Phase1Store(args.db)
    analyze = command_analyzer(args.analyze_command)

    keyframe = (
        None if args.no_media else keyframe_probe(args.keyframes or args.db.parent / "keyframes")
    )
    transcript = None if args.no_media else whisper_transcript_probe()

    summaries = []
    for item in items:
        result = run_phase_1(
            item, store, analyze=analyze, extract_keyframe=keyframe, extract_transcript=transcript
        )
        summaries.append(summarize(result))

    print(json.dumps(summaries, ensure_ascii=False, indent=2))
    return 0 if not any(summary["failed"] for summary in summaries) else 1


if __name__ == "__main__":
    raise SystemExit(main())
