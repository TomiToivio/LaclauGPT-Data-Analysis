"""Small shared helpers for the minimal Multimodality steps (#905).

Paths, prompt loading and hashing live here so each step file stays about its own job.
Nothing here touches the network or the database.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).parent
PROMPT_DIR = PACKAGE_DIR / "prompts"
PROMPT_ID_PREFIX = "mm-minimal"
GENERATOR = "AI (愛) - Don't Collapse The Wave Function!"

#: Artifacts are private working material and never belong in Git.
DEFAULT_OUT_DIR = Path("data/multimodality/minimal")


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def out_root() -> Path:
    override = os.getenv("LACLAUGPT_MM_MINIMAL_OUT", "").strip()
    return Path(override) if override else DEFAULT_OUT_DIR


def safe_key(text: str) -> str:
    """A filesystem-safe, collision-resistant artifact key."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", str(text or "")).strip("-").lower()[:48]
    digest = hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:12]
    return f"{slug}-{digest}" if slug else digest


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_prompt(name: str) -> str:
    """Read one human-written system prompt verbatim."""
    path = PROMPT_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f"missing system prompt: {path}")
    return path.read_text(encoding="utf-8").strip()


def prompt_identity(name: str) -> tuple[str, str]:
    """Return ``(prompt_id, sha256)`` for one prompt file."""
    prompt = load_prompt(name)
    return f"{PROMPT_ID_PREFIX}/{Path(name).stem}", hashlib.sha256(
        prompt.encode("utf-8")
    ).hexdigest()


@dataclass
class Material:
    """One source item entering the minimal pipeline.

    ``metadata`` stays opaque: it is passed to the model as context and stored as given.
    ``media_path`` is a local, authorised file; nothing here downloads anything.
    """

    source_url: str
    project_id: str = ""
    platform: str = ""
    captured_at: str = ""
    language: str = ""
    title: str = ""
    text: str = ""
    media_path: str = ""
    media_type: str = "text_only"
    record_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    transcript_path: str = ""

    @classmethod
    def from_dict(cls, row: dict[str, Any]) -> Material:
        if not isinstance(row, dict) or not str(row.get("source_url") or "").strip():
            raise ValueError("every record needs a source_url")
        media_type = str(
            row.get("media_type") or ("text_only" if not row.get("media_path") else "")
        )
        if not media_type:
            suffix = Path(str(row.get("media_path"))).suffix.lower()
            media_type = "video" if suffix in {".mp4", ".mov", ".webm", ".mkv"} else "image"
        return cls(
            source_url=str(row["source_url"]).strip(),
            project_id=str(row.get("project_id") or ""),
            platform=str(row.get("platform") or ""),
            captured_at=str(row.get("captured_at") or ""),
            language=str(row.get("language") or ""),
            title=str(row.get("title") or ""),
            text=str(row.get("text") or ""),
            media_path=str(row.get("media_path") or ""),
            media_type=media_type,
            record_id=str(row.get("record_id") or ""),
            metadata=row.get("metadata") or {},
            transcript_path=str(row.get("transcript_path") or ""),
        )

    @property
    def key(self) -> str:
        return safe_key(self.source_url)

    def source_block(
        self, *, duration_s: float | None, present: list[str], missing: list[str]
    ) -> dict:
        return {
            "source_url": self.source_url,
            "record_id": self.record_id,
            "project_id": self.project_id,
            "platform": self.platform,
            "captured_at": self.captured_at,
            "language": self.language,
            "media_type": self.media_type,
            "duration_s": duration_s,
            "modes_present": present,
            "modes_missing": missing,
        }


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    return path


def write_json(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def read_text(path: str | Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
