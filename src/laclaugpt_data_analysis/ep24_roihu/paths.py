"""Private EP24 runtime layout on Roihu (#1049).

`private_paths` maps the private checkout root to the expected source, codebook, run,
data, media and output paths; `ensure_private_layout` fails closed when any required
input is missing and creates the output directories; `load_yaml` reads the run config.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def private_paths(root: str | Path) -> dict[str, Path]:
    base = Path(root)
    return {
        "root": base,
        "research_notes": base / "source" / "research_notes.xlsx",
        "entities": base / "source" / "entities.xlsx",
        "themes": base / "source" / "themes.xlsx",
        "finland": base / "source" / "ep24_finland_dashboard_9_1_2026.csv",
        "poland": base / "source" / "ep24_poland_dashboard_9_1_2026.csv",
        "common_codebook": base / "codebooks" / "ep24_common_private.json",
        "fi_codebook": base / "codebooks" / "ep24_finland_private.json",
        "pl_codebook": base / "codebooks" / "ep24_poland_private.json",
        "config": base / "run" / "ep24_roihu.yaml",
        "db": base / "data" / "ep24.sqlite3",
        "data": base / "data",
        "media": base / "media",
        "keyframes": base / "keyframes",
        "logs": base / "logs",
        "outputs": base / "outputs",
        "qa": base / "qa",
        "provenance": base / "provenance",
    }


def ensure_private_layout(root: str | Path) -> dict[str, Path]:
    paths = private_paths(root)
    required = (
        "research_notes",
        "entities",
        "themes",
        "finland",
        "poland",
        "common_codebook",
        "fi_codebook",
        "pl_codebook",
        "config",
    )
    missing = [str(paths[key]) for key in required if not paths[key].exists()]
    if missing:
        raise FileNotFoundError("EP24 private runtime missing:\n  - " + "\n  - ".join(missing))
    for key in ("data", "media", "keyframes", "logs", "outputs", "qa", "provenance"):
        paths[key].mkdir(parents=True, exist_ok=True)
    return paths


def load_yaml(path: Path) -> dict[str, Any]:
    import yaml

    return dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
