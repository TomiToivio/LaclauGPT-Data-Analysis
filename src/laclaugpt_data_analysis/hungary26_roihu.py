"""Local SQLite/CSV Hungary26 multimodal runner for CSC Roihu.

This module is intentionally separate from the hand-maintained Phase 0 core in
``laclaugpt/``. It uses local files + SQLite for resumability, materializes
Allas media before inference, extracts bounded keyframes with ffmpeg, attaches
actual image bytes/paths to local Ollama, and exports researcher-readable CSVs.

MongoDB and Redis are deliberately not part of this runtime.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .checksums import sha256_file
from .hungary26 import WorkbookRecord, deterministic_pilot, load_hungary26_workbook
from .hungary26_phase2 import run_phase2
from .roihu_common import git_sha, sha256_text, stable_json
from .staging import MediaStager, StagingPolicy
from .storage import S3ArtifactStore

DEFAULT_MODEL = "gemma4:12b"
DEFAULT_PRIVATE_ROOT = Path("data/private/hungary26")
STAGES = ("download", "frames", "asr", "ocr", "vision", "summary", "discourse")


def runtime_fingerprint(
    *, record: WorkbookRecord, model: str, prompt_version: str, codebook_hash: str, config_hash: str
) -> str:
    """Compute a unique hash over source + media ref + model + prompts + codebook for deduplication."""
    return sha256_text(
        stable_json(
            {
                "source": record.exact_fingerprint,
                "media_ref": record.media_ref,
                "model": model,
                "prompt_version": prompt_version,
                "codebook_hash": codebook_hash,
                "config_hash": config_hash,
            }
        )
    )


@dataclass(frozen=True)
class StageResult:
    """Immutable result of one pipeline stage with success status, fingerprint and optional error."""

    document_id: str
    stage: str
    fingerprint: str
    status: str
    payload: dict[str, Any]
    error: str = ""


class Hungary26State:
    """Small explicit SQLite state store with downstream invalidation."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self) -> sqlite3.Connection:
        """Open a connection to the state SQLite database with Row factory for dict-like access."""
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init(self) -> None:
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS records (
                    document_id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    source_url TEXT,
                    post_id TEXT,
                    media_id TEXT NOT NULL,
                    workbook TEXT NOT NULL,
                    sheet TEXT NOT NULL,
                    row_number INTEGER NOT NULL,
                    source_fingerprint TEXT NOT NULL,
                    raw_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS stages (
                    document_id TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (document_id, stage)
                );
                CREATE TABLE IF NOT EXISTS run_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS representations (
                    document_id TEXT NOT NULL, item_id TEXT NOT NULL,
                    kind TEXT NOT NULL, payload_json TEXT NOT NULL,
                    PRIMARY KEY (document_id, item_id)
                );
                CREATE TABLE IF NOT EXISTS asr (
                    document_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ocr (
                    document_id TEXT NOT NULL, item_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (document_id, item_id)
                );
                CREATE TABLE IF NOT EXISTS frames (
                    document_id TEXT NOT NULL, item_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (document_id, item_id)
                );
                CREATE TABLE IF NOT EXISTS social_semiotic_preanalysis (
                    document_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS laclau_analysis (
                    document_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL
                );
                """
            )

    def upsert_record(self, record: WorkbookRecord) -> None:
        with self.connect() as db:
            db.execute(
                """
                INSERT INTO records (
                    document_id, platform, source_url, post_id, media_id,
                    workbook, sheet, row_number, source_fingerprint, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    platform=excluded.platform,
                    source_url=excluded.source_url,
                    post_id=excluded.post_id,
                    media_id=excluded.media_id,
                    workbook=excluded.workbook,
                    sheet=excluded.sheet,
                    row_number=excluded.row_number,
                    source_fingerprint=excluded.source_fingerprint,
                    raw_json=excluded.raw_json
                """,
                (
                    record.document_id,
                    record.platform,
                    record.source_url,
                    record.post_id,
                    record.media_id,
                    record.workbook,
                    record.sheet,
                    record.row_number,
                    record.exact_fingerprint,
                    stable_json(record.to_dict()),
                ),
            )

    def cached(self, document_id: str, stage: str, fingerprint: str) -> dict[str, Any] | None:
        """Return a previously computed payload if the stage exists with matching fingerprint."""
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM stages WHERE document_id=? AND stage=?",
                (document_id, stage),
            ).fetchone()
        if not row or row["status"] != "ok" or row["fingerprint"] != fingerprint:
            return None
        return json.loads(row["payload_json"])

    def write_stage(self, result: StageResult) -> None:
        """Upsert a stage result, incrementing attempt count on each insertion."""
        with self.connect() as db:
            previous = db.execute(
                "SELECT attempt_count FROM stages WHERE document_id=? AND stage=?",
                (result.document_id, result.stage),
            ).fetchone()
            attempts = (int(previous["attempt_count"]) if previous else 0) + 1
            db.execute(
                """
                INSERT INTO stages (
                    document_id, stage, fingerprint, status, attempt_count,
                    payload_json, error, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id, stage) DO UPDATE SET
                    fingerprint=excluded.fingerprint,
                    status=excluded.status,
                    attempt_count=excluded.attempt_count,
                    payload_json=excluded.payload_json,
                    error=excluded.error,
                    updated_at=excluded.updated_at
                """,
                (
                    result.document_id,
                    result.stage,
                    result.fingerprint,
                    result.status,
                    attempts,
                    stable_json(result.payload),
                    result.error,
                    time.time(),
                ),
            )
            if result.status == "ok":
                index = STAGES.index(result.stage)
                for downstream in STAGES[index + 1 :]:
                    db.execute(
                        "DELETE FROM stages WHERE document_id=? AND stage=? AND fingerprint<>?",
                        (result.document_id, downstream, result.fingerprint),
                    )

    def write_metadata(self, key: str, value: Any) -> None:
        """Store or overwrite a run metadata key with stable JSON encoding."""
        with self.connect() as db:
            db.execute(
                "INSERT INTO run_metadata(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, stable_json(value)),
            )

    def write_evidence(
        self,
        table: str,
        document_id: str,
        item_id: str,
        payload: dict[str, Any],
        *,
        kind: str = "",
    ) -> None:
        """Insert evidence (representations/ASR/OCR/frames/social_semiotic/laclau) into the correct SQLite table."""
        allowed = {
            "representations",
            "asr",
            "ocr",
            "frames",
            "social_semiotic_preanalysis",
            "laclau_analysis",
        }
        if table not in allowed:
            raise ValueError(f"unsupported Hungary26 evidence table: {table}")
        with self.connect() as db:
            if table == "representations":
                db.execute(
                    "INSERT OR REPLACE INTO representations VALUES (?, ?, ?, ?)",
                    (document_id, item_id, kind, stable_json(payload)),
                )
            elif table in {"ocr", "frames"}:
                db.execute(
                    f"INSERT OR REPLACE INTO {table} VALUES (?, ?, ?)",
                    (document_id, item_id, stable_json(payload)),
                )
            else:
                db.execute(
                    f"INSERT OR REPLACE INTO {table} VALUES (?, ?)",
                    (document_id, stable_json(payload)),
                )

    def rows(self) -> list[dict[str, Any]]:
        """Join records with stages into flat dashboard rows including per-stage status/errors/output."""
        with self.connect() as db:
            records = db.execute("SELECT * FROM records ORDER BY platform, document_id").fetchall()
            stages = db.execute("SELECT * FROM stages").fetchall()
        stage_map: dict[tuple[str, str], sqlite3.Row] = {
            (row["document_id"], row["stage"]): row for row in stages
        }
        output: list[dict[str, Any]] = []
        for row in records:
            raw = json.loads(row["raw_json"])
            flat = {
                **raw,
                "source_fingerprint": row["source_fingerprint"],
            }
            for stage in STAGES:
                item = stage_map.get((row["document_id"], stage))
                flat[f"{stage}_status"] = item["status"] if item else ""
                flat[f"{stage}_error"] = item["error"] if item else ""
                flat[f"{stage}_output"] = item["payload_json"] if item else ""
            output.append(flat)
        return output


def private_paths(root: str | Path) -> dict[str, Path]:
    """Build path dictionaries for the hungary26 private workspace (root + Instagram/TikTok sources)."""
    base = Path(root)
    return {
        "root": base,
        "instagram": base / "source" / "hungary2026_instagram.xlsx",
        "tiktok": base / "source" / "hungary2026_tiktok.xlsx",
        "codebook": base / "codebooks" / "hungary26_private.json",
        "config": base / "run" / "hungary26_roihu.yaml",
        "db": base / "data" / "hungary26.sqlite3",
        "data": base / "data",
        "media": base / "media",
        "keyframes": base / "keyframes",
        "logs": base / "logs",
        "outputs": base / "outputs",
        "graphs": base / "graphs",
        "qa": base / "qa",
        "provenance": base / "provenance",
    }


def ensure_private_layout(root: str | Path) -> dict[str, Path]:
    """Validate required source files exist (Instagram/TikTok/codebook/config) and create working directories."""
    paths = private_paths(root)
    required = ("instagram", "tiktok", "codebook", "config")
    missing = [str(paths[name]) for name in required if not paths[name].exists()]
    if missing:
        raise FileNotFoundError("Hungary26 private runtime missing:\n  - " + "\n  - ".join(missing))
    for name in ("data", "media", "keyframes", "logs", "outputs", "graphs", "qa", "provenance"):
        paths[name].mkdir(parents=True, exist_ok=True)
    return paths


def load_records(paths: dict[str, Path]) -> list[WorkbookRecord]:
    """Load workbook records from both Instagram and TikTok Excel sources."""
    return [
        *load_hungary26_workbook(paths["instagram"], platform="instagram"),
        *load_hungary26_workbook(paths["tiktok"], platform="tiktok"),
    ]


def _config(path: Path) -> dict[str, Any]:
    import yaml

    return dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def build_store(config: dict[str, Any]) -> S3ArtifactStore:
    """Create an S3 artifact store from config or environment variables (Allas bucket)."""
    bucket = str(config.get("allas_bucket") or os.getenv("LACLAUGPT_S3_BUCKET") or "")
    if not bucket:
        raise ValueError(
            "Hungary26 Allas bucket is required in private config or LACLAUGPT_S3_BUCKET"
        )
    return S3ArtifactStore(
        bucket=bucket,
        endpoint_url=str(
            config.get("allas_endpoint") or os.getenv("LACLAUGPT_S3_ENDPOINT_URL") or ""
        )
        or None,
        region=str(config.get("allas_region") or os.getenv("LACLAUGPT_S3_REGION") or "") or None,
        prefix=str(config.get("allas_prefix") or ""),
        signature_version=str(config.get("allas_signature_version") or "s3"),
        addressing_style=str(config.get("allas_addressing_style") or "auto"),
    )


def normalize_object_ref(media_ref: str, bucket: str) -> str:
    """Ensure a media reference starts with ``s3://bucket/`` for the configured bucket."""
    ref = str(media_ref or "").strip()
    if not ref:
        return ""
    if ref.startswith("s3://"):
        return ref
    return f"s3://{bucket}/{ref.lstrip('/')}"


def extract_keyframes(
    video: Path, target_dir: Path, *, max_frames: int = 3
) -> list[dict[str, Any]]:
    """Extract deterministic evenly-spaced frames without importing OpenCV."""
    target_dir.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration = max(float(probe.stdout.strip() or "0"), 0.0)
    if duration <= 0:
        timestamps = [0.0]
    else:
        count = min(max_frames, 3)
        timestamps = [duration * (i + 1) / (count + 1) for i in range(count)]
    frames: list[dict[str, Any]] = []
    for i, timestamp in enumerate(timestamps, start=1):
        target = target_dir / f"frame_{i:02d}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{timestamp:.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(target),
            ],
            check=True,
        )
        frames.append(
            {
                "frame_id": f"f{i}",
                "timestamp_seconds": round(timestamp, 3),
                "path": str(target),
                "sha256": sha256_file(target),
            }
        )
    return frames


def maybe_transcribe_audio(media_path: Path, config: dict[str, Any]) -> dict[str, Any]:
    """Local ASR with explicit coverage states; never falls back to cloud."""
    if not bool(config.get("enable_asr", True)):
        return {"coverage": "not_processed", "text": "", "reason": "enable_asr=false"}
    try:
        from faster_whisper import WhisperModel
    except Exception as exc:
        return {
            "coverage": "unsupported",
            "text": "",
            "reason": f"faster-whisper unavailable: {exc}",
        }
    try:
        model_name = str(config.get("asr_model", "large-v3-turbo"))
        compute_type = str(config.get("asr_compute_type", "float16"))
        whisper = WhisperModel(model_name, device="cuda", compute_type=compute_type)
        segments, info = whisper.transcribe(str(media_path), beam_size=1, vad_filter=True)
        spans: list[dict[str, Any]] = []
        text_parts: list[str] = []
        for index, segment in enumerate(segments):
            text = str(segment.text or "").strip()
            if not text:
                continue
            text_parts.append(text)
            spans.append(
                {
                    "segment_id": index,
                    "start_seconds": float(segment.start),
                    "end_seconds": float(segment.end),
                    "text": text,
                }
            )
        return {
            "coverage": "processed",
            "text": " ".join(text_parts),
            "segments": spans,
            "language": str(getattr(info, "language", "") or ""),
            "model": model_name,
            "evidence_type": "asr_from_materialized_audio",
        }
    except Exception as exc:
        return {"coverage": "failed", "text": "", "reason": str(exc)}


def ollama_chat(
    *,
    model: str,
    system: str,
    user: str,
    images: Iterable[str] = (),
    num_ctx: int = 32768,
    num_predict: int = 2048,
) -> str:
    """Send a single chat request to Ollama (multimodal when ``images`` are provided)."""
    if model != DEFAULT_MODEL and not os.getenv("LACLAUGPT_HUNGARY26_ALLOW_MODEL_OVERRIDE"):
        raise ValueError(f"Hungary26 Roihu test requires {DEFAULT_MODEL}; got {model}")
    import ollama

    message: dict[str, Any] = {"role": "user", "content": user}
    image_list = [str(Path(path)) for path in images]
    if image_list:
        for path in image_list:
            if not Path(path).is_file():
                raise FileNotFoundError(f"multimodal attachment is not a local file: {path}")
        message["images"] = image_list
    response = ollama.chat(
        model=model,
        messages=[{"role": "system", "content": system}, message],
        options={"temperature": 0.0, "num_ctx": num_ctx, "num_predict": num_predict},
    )
    return str(response["message"]["content"])


OCR_SYSTEM = """Transcribe only text directly visible in the supplied Hungary26 frame.
Return JSON with keys text, language, uncertainty. Preserve Hungarian spelling and diacritics.
Do not summarize, interpret, classify, translate, or infer political meaning. If no readable
text is present, return an empty text string."""

VISION_SYSTEM = """You are performing evidence-first multimodal social-science analysis.
Describe only what is directly visible in the supplied Hungary26 frame. Preserve Hungarian
text exactly when readable. Distinguish direct observation from interpretation. Do not infer
party alignment, ideology or populism from identity metadata. State uncertainty explicitly."""

SUMMARY_SYSTEM = """Synthesize Hungary26 source evidence conservatively. Separate caption,
visual observations, text-on-screen and any transcript. Preserve Hungarian wording as evidence.
Return JSON with keys summary, actors, entities, topics, evidence, uncertainty_notes."""

DISCOURSE_SYSTEM = """Perform cautious Laclau/Mouffe/Palonen-inspired discourse analysis of
the supplied Hungary26 evidence. Return JSON with keys signifiers, demands, collective_subjects,
frontiers, affects, chains_equivalence, chains_difference, nodal_point_candidates,
floating_signifier_candidates, empty_signifier_candidates, evidence, uncertainty_notes.
Co-occurrence is not articulation; disagreement is not automatically antagonism; actor or party
identity is context rather than proof. Abstain when evidence is weak."""


def _parse_object(raw: str) -> dict[str, Any]:
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("model JSON response must be an object")
    return parsed


def _stage_download(
    record: WorkbookRecord,
    state: Hungary26State,
    paths: dict[str, Path],
    fp: str,
    config: dict[str, Any],
    object_ref: str,
) -> dict[str, Any] | None:
    """Stage 'download': stage the media object locally, or record the error and give up."""
    download = state.cached(record.document_id, "download", fp)
    if not download:
        try:
            store = build_store(config)
            stager = MediaStager(
                store,
                paths["media"],
                policy=StagingPolicy(
                    max_cache_bytes=None, max_object_bytes=None, max_age_seconds=0
                ),
                project_id="hungary26",
            )
            staged = stager.stage(object_ref)
            if not staged.local_available or staged.path is None:
                raise RuntimeError(staged.reason or staged.status)
            download = {
                "object_ref_hash": sha256_text(object_ref),
                "local_path": str(staged.path),
                "byte_size": staged.byte_size,
                "sha256": sha256_file(staged.path),
            }
            state.write_stage(StageResult(record.document_id, "download", fp, "ok", download))
        except Exception as exc:
            state.write_stage(
                StageResult(record.document_id, "download", fp, "error", {}, str(exc))
            )
            return None

    return download


def _stage_frames(
    record: WorkbookRecord,
    state: Hungary26State,
    paths: dict[str, Path],
    fp: str,
    download: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    """Stage 'frames': extract up to `max_keyframes` keyframes from the staged video."""
    frames_payload = state.cached(record.document_id, "frames", fp)
    if not frames_payload:
        try:
            frames = extract_keyframes(
                Path(download["local_path"]),
                paths["keyframes"] / record.document_id,
                max_frames=int(config.get("max_keyframes", 3)),
            )
            frames_payload = {"frames": frames}
            state.write_stage(StageResult(record.document_id, "frames", fp, "ok", frames_payload))
            for frame in frames:
                state.write_evidence("frames", record.document_id, frame["frame_id"], frame)
        except Exception as exc:
            state.write_stage(StageResult(record.document_id, "frames", fp, "error", {}, str(exc)))
            return None

    return frames_payload


def _stage_asr(
    record: WorkbookRecord,
    state: Hungary26State,
    fp: str,
    download: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    """Stage 'asr': transcribe the audio track; every coverage outcome is written as a stage record."""
    asr = state.cached(record.document_id, "asr", fp)
    if not asr:
        asr = maybe_transcribe_audio(Path(download["local_path"]), config)
        state.write_stage(
            StageResult(
                record.document_id,
                "asr",
                fp,
                "ok"
                if asr.get("coverage") in {"processed", "not_processed", "unsupported"}
                else "error",
                asr,
                "" if asr.get("coverage") != "failed" else str(asr.get("reason") or "ASR failed"),
            )
        )
        state.write_evidence("asr", record.document_id, "asr", asr)
        state.write_evidence(
            "representations",
            record.document_id,
            f"{record.document_id}:asr",
            asr,
            kind="asr",
        )

    return asr


def _stage_ocr(
    record: WorkbookRecord,
    state: Hungary26State,
    fp: str,
    frames_payload: dict[str, Any],
    config: dict[str, Any],
    model: str,
) -> dict[str, Any] | None:
    """Stage 'ocr': read on-screen text from each keyframe with the vision model."""
    ocr = state.cached(record.document_id, "ocr", fp)
    if not ocr:
        try:
            items = []
            for frame in frames_payload["frames"]:
                raw = ollama_chat(
                    model=model,
                    system=OCR_SYSTEM,
                    user=f"Frame {frame['frame_id']} at {frame['timestamp_seconds']} seconds.",
                    images=[frame["path"]],
                    num_predict=int(config.get("ocr_num_predict", 512)),
                )
                parsed = _parse_object(raw)
                item = {
                    "frame_id": frame["frame_id"],
                    "timestamp_seconds": frame["timestamp_seconds"],
                    "frame_sha256": frame["sha256"],
                    "text": str(parsed.get("text") or ""),
                    "language": str(parsed.get("language") or ""),
                    "uncertainty": parsed.get("uncertainty"),
                    "evidence_type": "ocr_from_direct_image_pixels",
                }
                items.append(item)
                state.write_evidence(
                    "ocr",
                    record.document_id,
                    frame["frame_id"],
                    item,
                )
            ocr = {"items": items}
            state.write_stage(StageResult(record.document_id, "ocr", fp, "ok", ocr))
            state.write_evidence(
                "representations",
                record.document_id,
                f"{record.document_id}:ocr",
                ocr,
                kind="ocr",
            )
        except Exception as exc:
            state.write_stage(StageResult(record.document_id, "ocr", fp, "error", {}, str(exc)))
            return None

    return ocr


def _stage_vision(
    record: WorkbookRecord,
    state: Hungary26State,
    fp: str,
    frames_payload: dict[str, Any],
    config: dict[str, Any],
    model: str,
) -> dict[str, Any] | None:
    """Stage 'vision': describe each keyframe directly from its pixels."""
    vision = state.cached(record.document_id, "vision", fp)
    if not vision:
        try:
            observations = []
            for frame in frames_payload["frames"]:
                text = ollama_chat(
                    model=model,
                    system=VISION_SYSTEM,
                    user=f"Frame {frame['frame_id']} at {frame['timestamp_seconds']} seconds.",
                    images=[frame["path"]],
                    num_predict=int(config.get("vision_num_predict", 768)),
                )
                observations.append(
                    {**frame, "analysis": text, "evidence_type": "direct_image_pixels"}
                )
            vision = {"observations": observations}
            state.write_stage(StageResult(record.document_id, "vision", fp, "ok", vision))
        except Exception as exc:
            state.write_stage(StageResult(record.document_id, "vision", fp, "error", {}, str(exc)))
            return None

    return vision


def _stage_summary(
    record: WorkbookRecord,
    state: Hungary26State,
    fp: str,
    asr: dict[str, Any],
    ocr: dict[str, Any],
    vision: dict[str, Any],
    model: str,
) -> dict[str, Any] | None:
    """Stage 'summary': the social-semiotic pre-analysis over caption, ASR, OCR and vision evidence."""
    summary = state.cached(record.document_id, "summary", fp)
    if not summary:
        try:
            prompt = stable_json(
                {
                    "caption_hu": record.caption,
                    "asr": asr,
                    "ocr": ocr,
                    "visual_observations": vision["observations"],
                    "source_provenance": {
                        "workbook": record.workbook,
                        "sheet": record.sheet,
                        "row": record.row_number,
                    },
                }
            )
            raw = ollama_chat(model=model, system=SUMMARY_SYSTEM, user=prompt)
            summary = {"raw": raw, "parsed": _parse_object(raw)}
            state.write_stage(StageResult(record.document_id, "summary", fp, "ok", summary))
            state.write_evidence(
                "social_semiotic_preanalysis",
                record.document_id,
                "summary",
                {
                    "caption": record.caption,
                    "asr": asr,
                    "ocr": ocr,
                    "visual": vision,
                    "summary": summary,
                },
            )
        except Exception as exc:
            state.write_stage(StageResult(record.document_id, "summary", fp, "error", {}, str(exc)))
            return None

    return summary


def _stage_discourse(
    record: WorkbookRecord,
    state: Hungary26State,
    fp: str,
    asr: dict[str, Any],
    ocr: dict[str, Any],
    vision: dict[str, Any],
    summary: dict[str, Any],
    model: str,
) -> None:
    """Stage 'discourse': the Laclau analysis over the multimodal evidence bundle."""
    if not state.cached(record.document_id, "discourse", fp):
        try:
            prompt = stable_json(
                {
                    "caption_hu": record.caption,
                    "asr_evidence": asr,
                    "ocr_evidence": ocr,
                    "multimodal_summary": summary["parsed"],
                    "visual_evidence": vision["observations"],
                }
            )
            raw = ollama_chat(model=model, system=DISCOURSE_SYSTEM, user=prompt)
            discourse = {"raw": raw, "parsed": _parse_object(raw)}
            state.write_stage(StageResult(record.document_id, "discourse", fp, "ok", discourse))
            state.write_evidence("laclau_analysis", record.document_id, "discourse", discourse)
        except Exception as exc:
            state.write_stage(
                StageResult(record.document_id, "discourse", fp, "error", {}, str(exc))
            )


def process_record(
    record: WorkbookRecord,
    *,
    state: Hungary26State,
    paths: dict[str, Path],
    config: dict[str, Any],
    model: str,
    codebook_hash: str,
    config_hash: str,
) -> None:
    """Run the full Stage 0→1→2 pipeline on one workbook record, skipping stages already completed."""
    state.upsert_record(record)
    fp = runtime_fingerprint(
        record=record,
        model=model,
        prompt_version="hungary26-roihu-v1",
        codebook_hash=codebook_hash,
        config_hash=config_hash,
    )
    bucket = str(config.get("allas_bucket") or os.getenv("LACLAUGPT_S3_BUCKET") or "")
    object_ref = normalize_object_ref(record.media_ref, bucket)
    if not object_ref:
        state.write_stage(
            StageResult(record.document_id, "download", fp, "error", {}, "missing media_ref")
        )
        return

    download = _stage_download(record, state, paths, fp, config, object_ref)
    if download is None:
        return
    frames_payload = _stage_frames(record, state, paths, fp, download, config)
    if frames_payload is None:
        return
    asr = _stage_asr(record, state, fp, download, config)
    ocr = _stage_ocr(record, state, fp, frames_payload, config, model)
    if ocr is None:
        return
    vision = _stage_vision(record, state, fp, frames_payload, config, model)
    if vision is None:
        return
    summary = _stage_summary(record, state, fp, asr, ocr, vision, model)
    if summary is None:
        return
    _stage_discourse(record, state, fp, asr, ocr, vision, summary, model)


def export_csvs(state: Hungary26State, paths: dict[str, Path]) -> dict[str, str]:
    """Export per-platform and combined CSVs for dashboard inspection, plus a failures file."""
    import pandas as pd

    rows = state.rows()
    frame = pd.DataFrame(rows)
    targets: dict[str, str] = {}
    for platform in ("instagram", "tiktok"):
        target = paths["data"] / f"{platform}.csv"
        frame[frame["platform"] == platform].to_csv(target, index=False)
        targets[platform] = str(target)
    combined = paths["data"] / "combined.csv"
    frame.to_csv(combined, index=False)
    targets["combined"] = str(combined)
    failure_cols = [
        col for col in frame.columns if col.endswith("_status") or col.endswith("_error")
    ]
    failures = frame[
        frame[[c for c in failure_cols if c.endswith("_status")]].eq("error").any(axis=1)
    ]
    failure_target = paths["data"] / "failures.csv"
    failures.to_csv(failure_target, index=False)
    targets["failures"] = str(failure_target)
    return targets


def select_records(records: list[WorkbookRecord], mode: str) -> list[WorkbookRecord]:
    """Filter records for smoke (one per platform), pilot (6 per platform), or all."""
    if mode == "smoke":
        selected = []
        for platform in ("instagram", "tiktok"):
            candidates = sorted(
                (r for r in records if r.platform == platform),
                key=lambda r: r.document_id,
            )
            if not candidates:
                raise RuntimeError(
                    f"Hungary26 Phase 2 smoke requires at least one {platform} record"
                )
            selected.append(candidates[0])
        return selected
    if mode == "pilot":
        return deterministic_pilot(records, per_platform=6)
    return records


def preflight(root: Path, model: str) -> dict[str, Any]:
    """Validate runtime prerequisites: binary tools (ffmpeg), Python deps (networkx/rdflib), hashes."""
    paths = ensure_private_layout(root)
    if model != DEFAULT_MODEL:
        raise ValueError(f"model must be {DEFAULT_MODEL}")
    for binary in ("ffmpeg", "ffprobe"):
        subprocess.run([binary, "-version"], check=True, capture_output=True)
    try:
        import networkx  # noqa: F401
        import rdflib  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("Hungary26 Phase 2 Roihu venv requires networkx and rdflib") from exc
    codebook_hash = sha256_file(paths["codebook"])
    config_hash = sha256_file(paths["config"])
    state = Hungary26State(paths["db"])
    state.write_metadata(
        "preflight", {"model": model, "codebook_hash": codebook_hash, "config_hash": config_hash}
    )
    return {
        "ok": True,
        "private_root": str(root),
        "model": model,
        "sqlite": str(paths["db"]),
        "codebook_hash": codebook_hash,
        "config_hash": config_hash,
    }


def write_validation_report(
    *,
    paths: dict[str, Path],
    state: Hungary26State,
    mode: str,
    selected: list[WorkbookRecord],
    csvs: dict[str, str],
    model: str,
    phase2: dict[str, Any] | None = None,
) -> Path:
    """Write a Markdown validation report with stage counts, CSV paths, Phase 2 metrics and record listing."""
    rows = state.rows()
    counts: dict[str, dict[str, int]] = {}
    for stage in STAGES:
        counts[stage] = {
            "ok": sum(row.get(f"{stage}_status") == "ok" for row in rows),
            "error": sum(row.get(f"{stage}_status") == "error" for row in rows),
        }
    job_id = os.getenv("SLURM_JOB_ID", "local")
    public_root = Path(__file__).resolve().parents[2]
    private_repo = paths["root"].parents[1]
    lines = [
        f"# Hungary26 Roihu validation {job_id}",
        "",
        f"- Mode: {mode}",
        f"- Model: {model}",
        f"- Slurm job ID: {job_id}",
        f"- Public Git SHA: {git_sha(public_root)}",
        f"- Private Git SHA: {git_sha(private_repo)}",
        f"- SQLite: {paths['db']}",
        f"- Records selected: {len(selected)}",
        "",
        "## Stage counts",
        "",
        "| Stage | OK | Error |",
        "| --- | ---: | ---: |",
        *[f"| {stage} | {counts[stage]['ok']} | {counts[stage]['error']} |" for stage in STAGES],
        "",
        "## CSV outputs",
        "",
        *[f"- {name}: {path}" for name, path in sorted(csvs.items())],
        "",
        "## Phase 2",
        "",
        f"- DNA statements: {(phase2 or {}).get('dna_statements', 0)}",
        f"- Actor congruence edges: {(phase2 or {}).get('actor_congruence_edges', 0)}",
        f"- Actor conflict edges: {(phase2 or {}).get('actor_conflict_edges', 0)}",
        f"- Concept congruence edges: {(phase2 or {}).get('concept_congruence_edges', 0)}",
        f"- SNA nodes: {(phase2 or {}).get('sna_nodes', 0)}",
        f"- SNA edges: {(phase2 or {}).get('sna_edges', 0)}",
        f"- RDF valid: {((phase2 or {}).get('rdf') or {}).get('valid', False)}",
        f"- RDF Turtle: {(phase2 or {}).get('rdf_turtle', '')}",
        "",
        "## Selected records",
        "",
        *[
            f"- {record.document_id} ({record.platform}; {record.workbook}:{record.sheet}:{record.row_number})"
            for record in selected
        ],
        "",
        "Phase 0 isolation is checked by the Slurm launcher before this runner starts.",
        "No source text is reproduced in this report.",
    ]
    target = paths["outputs"] / f"roihu-phase2-{job_id}.md"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for the Hungary26 Roihu pipeline (preflight, smoke, pilot, full, resume modes)."""
    parser = argparse.ArgumentParser(prog="laclaugpt-hungary26-roihu")
    parser.add_argument(
        "mode",
        choices=("preflight", "smoke", "pilot", "full", "resume"),
        nargs="?",
        default="smoke",
    )
    parser.add_argument(
        "--private-root",
        type=Path,
        default=Path(os.getenv("LACLAUGPT_HUNGARY26_PRIVATE_ROOT", str(DEFAULT_PRIVATE_ROOT))),
    )
    parser.add_argument("--model", default=os.getenv("OLLAMA_MODEL", DEFAULT_MODEL))
    args = parser.parse_args(argv)

    report = preflight(args.private_root, args.model)
    if args.mode == "preflight":
        print(json.dumps(report, indent=2))
        return 0

    paths = ensure_private_layout(args.private_root)
    config = _config(paths["config"])
    config["model"] = DEFAULT_MODEL
    state = Hungary26State(paths["db"])
    records = select_records(load_records(paths), args.mode)
    codebook_hash = sha256_file(paths["codebook"])
    config_hash = sha256_text(stable_json(config))

    state.write_metadata(
        "run",
        {
            "mode": args.mode,
            "model": DEFAULT_MODEL,
            "record_count": len(records),
            "codebook_hash": codebook_hash,
            "config_hash": config_hash,
        },
    )
    for record in records:
        process_record(
            record,
            state=state,
            paths=paths,
            config=config,
            model=DEFAULT_MODEL,
            codebook_hash=codebook_hash,
            config_hash=config_hash,
        )

    csvs = export_csvs(state, paths)
    phase2 = run_phase2(
        rows=state.rows(),
        private_root=paths["root"],
        db_path=paths["db"],
        model=DEFAULT_MODEL,
        codebook_version=codebook_hash,
        ollama_chat=ollama_chat,
    )
    markdown_report = write_validation_report(
        paths=paths,
        state=state,
        mode=args.mode,
        selected=records,
        csvs=csvs,
        model=DEFAULT_MODEL,
        phase2=phase2,
    )
    result = {
        **report,
        "mode": args.mode,
        "records_selected": len(records),
        "csvs": csvs,
        "validation_report": str(markdown_report),
        "phase2": phase2,
    }
    target = paths["outputs"] / f"roihu-phase2-{os.getenv('SLURM_JOB_ID', 'local')}.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
