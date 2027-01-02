"""Preflight and the validation report of the EP24 Roihu runner (#1049).

`preflight` checks the private layout, loads the codebooks and config, refuses
cloud_fallback, requires ffmpeg/ffprobe and returns the paths/entries/config plus the
preflight report dict. `write_validation_report` writes the Markdown report with the
stage counts and output paths; `public_root` is the public checkout root used for its
Git SHA line.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from ..ep24_phase2 import ensure_phase2_tables
from ..roihu_common import git_sha
from .codebooks import load_private_codebooks
from .constants import STAGES
from .paths import ensure_private_layout, load_yaml
from .state import EP24State


def public_root() -> Path:
    return Path(__file__).resolve().parents[3]


def preflight(root: str | Path, model: str):
    paths = ensure_private_layout(root)
    entries, book_hash = load_private_codebooks(paths)
    config = load_yaml(paths["config"])
    if config.get("cloud_fallback", False):
        raise ValueError("cloud_fallback must be false")
    for binary in ("ffmpeg", "ffprobe"):
        subprocess.run([binary, "-version"], check=True, capture_output=True)
    state = EP24State(paths["db"])
    ensure_phase2_tables(paths["db"])
    with state.connect() as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return (
        paths,
        entries,
        book_hash,
        config,
        {
            "private_root": str(paths["root"]),
            "model": model,
            "codebook_entries": len(entries),
            "codebook_hash": book_hash,
            "sqlite": str(paths["db"]),
            "cloud_fallback": False,
            "phase1_multimodal_tables": sorted(tables),
        },
    )


def write_validation_report(
    *,
    paths: dict[str, Path],
    state: EP24State,
    mode: str,
    model: str,
    selected: list[tuple[str, dict[str, Any]]],
    outputs: dict[str, str],
) -> Path:
    rows = state.rows()
    counts = {
        stage: {
            "ok": sum(row.get(f"ep24_{stage}_status") == "ok" for row in rows),
            "error": sum(row.get(f"ep24_{stage}_status") == "error" for row in rows),
        }
        for stage in STAGES
    }
    job = os.getenv("SLURM_JOB_ID", "local")
    public_root = Path(__file__).resolve().parents[2]
    private_repo = paths["root"].parents[1]
    lines = [
        f"# EP24 Roihu reprocessing report {job}",
        "",
        f"- Mode: {mode}",
        f"- Model: {model}",
        f"- Slurm job ID: {job}",
        f"- Public Git SHA: {git_sha(public_root())}",
        f"- Private Git SHA: {git_sha(private_repo)}",
        f"- Records selected: {len(selected)}",
        f"- SQLite: {paths['db']}",
        "",
        "## Stage counts",
        "",
        "| Stage | OK | Error |",
        "| --- | ---: | ---: |",
        *[f"| {stage} | {counts[stage]['ok']} | {counts[stage]['error']} |" for stage in STAGES],
        "",
        "## Outputs",
        "",
        *[f"- {name}: {path}" for name, path in sorted(outputs.items())],
        "",
        "Phase 0 dependency isolation is covered by public regression tests.",
        "No sensitive source text is reproduced in this report.",
    ]
    target = paths["outputs"] / f"roihu-reprocess-{job}.md"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
