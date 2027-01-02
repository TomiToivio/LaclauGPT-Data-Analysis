"""Media materialisation, legacy representations, keyframes and optional ASR (#1049).

`resolve_media_ref` and `materialize_media` bring a row's local or Allas reference into
the private media directory; `existing_representations` lists the source text and the
legacy OCR/ASR/translation evidence without fabricating new evidence; `derive_frames`
turns a still image into one frame and a video into extracted keyframes;
`maybe_transcribe_audio` is the optional slower-whisper pass (explicit coverage states
when disabled or unsupported).
"""

from __future__ import annotations

import mimetypes
import os
import shutil
from pathlib import Path
from typing import Any

from ..hungary26_roihu import build_store, extract_keyframes, normalize_object_ref, sha256_file
from ..staging import MediaStager, StagingPolicy
from .constants import MEDIA_FIELDS, OCR_FIELDS, URL_FIELDS
from .records import clean, source_text


def _media_mapping(config: dict[str, Any]) -> dict[str, str]:
    mapping = config.get("media_mapping") or {}
    if isinstance(mapping, dict):
        return {str(key): str(value) for key, value in mapping.items()}
    return {}


def resolve_media_ref(row: dict[str, Any], config: dict[str, Any]) -> str:
    for field in MEDIA_FIELDS:
        value = clean(row.get(field))
        if value:
            return value
    mapping = _media_mapping(config)
    for field in ("new_id", "video_id", "old_id", *URL_FIELDS):
        value = clean(row.get(field))
        if value and value in mapping:
            return mapping[value]
    return ""


def _materialize_local(source: Path, target_dir: Path, record_id: str) -> Path:
    if not source.is_file():
        raise FileNotFoundError(source)
    target_dir.mkdir(parents=True, exist_ok=True)
    suffix = source.suffix or ".bin"
    target = target_dir / f"{record_id}{suffix}"
    if target.exists() and sha256_file(target) == sha256_file(source):
        return target
    shutil.copy2(source, target)
    return target


def materialize_media(
    *,
    row: dict[str, Any],
    record_id: str,
    paths: dict[str, Path],
    config: dict[str, Any],
) -> dict[str, Any]:
    ref = resolve_media_ref(row, config)
    if not ref:
        return {"coverage": "not_provided", "source_ref": "", "local_path": ""}
    candidate = Path(os.path.expanduser(ref))
    try:
        if candidate.is_file():
            local = _materialize_local(candidate, paths["media"], record_id)
        else:
            bucket = str(config.get("allas_bucket") or os.getenv("LACLAUGPT_S3_BUCKET") or "")
            if not bucket:
                return {
                    "coverage": "not_processed",
                    "source_ref": ref,
                    "local_path": "",
                    "reason": "no Allas bucket configured",
                }
            object_ref = normalize_object_ref(ref, bucket)
            stager = MediaStager(
                build_store(config),
                paths["media"],
                policy=StagingPolicy(
                    max_cache_bytes=None, max_object_bytes=None, max_age_seconds=0
                ),
                project_id="ep24",
            )
            staged = stager.stage(object_ref)
            if not staged.local_available or staged.path is None:
                raise RuntimeError(staged.reason or staged.status)
            local = Path(staged.path)
        mime = mimetypes.guess_type(local.name)[0] or "application/octet-stream"
        size = local.stat().st_size
        if size <= 0:
            raise ValueError("materialized media is empty")
        return {
            "coverage": "processed",
            "source_ref": ref,
            "local_path": str(local),
            "byte_size": size,
            "sha256": sha256_file(local),
            "mime_type": mime,
        }
    except Exception as exc:
        return {
            "coverage": "failed",
            "source_ref": ref,
            "local_path": "",
            "reason": str(exc),
        }


def existing_representations(row: dict[str, Any], record_id: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    caption = source_text(row)
    if caption:
        items.append(
            {
                "representation_id": f"{record_id}:source-text",
                "type": "source_text",
                "modality": "linguistic",
                "text": caption,
                "verification": "original_or_legacy_source",
            }
        )
    for index, field in enumerate(OCR_FIELDS, start=1):
        value = clean(row.get(field))
        if value:
            items.append(
                {
                    "representation_id": f"{record_id}:legacy-ocr:{index}",
                    "type": "ocr",
                    "modality": "typographic",
                    "text": value,
                    "verification": "legacy-derived-not-reverified",
                }
            )
    transcript = clean(row.get("whisper_transcript"))
    if transcript:
        items.append(
            {
                "representation_id": f"{record_id}:legacy-asr",
                "type": "asr",
                "modality": "auditory",
                "text": transcript,
                "verification": "legacy-derived-not-reverified",
            }
        )
    translated = clean(row.get("whisper_translated"))
    if translated:
        items.append(
            {
                "representation_id": f"{record_id}:legacy-asr-translation",
                "type": "translation",
                "modality": "linguistic",
                "text": translated,
                "verification": "legacy-derived-not-reverified",
            }
        )
    return {"items": items}


def _is_image(path: Path) -> bool:
    return path.suffix.casefold() in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}


def _is_video(path: Path) -> bool:
    return path.suffix.casefold() in {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}


def derive_frames(
    media: dict[str, Any], paths: dict[str, Path], record_id: str, config: dict[str, Any]
) -> list[dict[str, Any]]:
    if media.get("coverage") != "processed":
        return []
    path = Path(media["local_path"])
    if _is_image(path):
        return [
            {
                "frame_id": "f1",
                "timestamp_seconds": 0.0,
                "path": str(path),
                "sha256": media["sha256"],
                "source": "still_image",
            }
        ]
    if _is_video(path):
        return extract_keyframes(
            path,
            paths["keyframes"] / record_id,
            max_frames=int(config.get("max_keyframes", 3)),
        )
    return []


def maybe_transcribe_audio(media: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Optional local ASR. Missing provider is an explicit coverage state, never silent."""
    if media.get("coverage") != "processed":
        return {"coverage": "not_provided", "text": ""}
    if not bool(config.get("enable_asr", False)):
        return {"coverage": "not_processed", "text": "", "reason": "enable_asr=false"}
    try:
        from faster_whisper import WhisperModel  # optional/lazy Roihu dependency
    except Exception as exc:
        return {
            "coverage": "unsupported",
            "text": "",
            "reason": f"faster-whisper unavailable: {exc}",
        }
    try:
        model_name = str(config.get("asr_model", "large-v3-turbo"))
        model = WhisperModel(
            model_name, device="cuda", compute_type=str(config.get("asr_compute_type", "float16"))
        )
        segments, info = model.transcribe(str(media["local_path"]), beam_size=1, vad_filter=True)
        parts: list[str] = []
        spans: list[dict[str, Any]] = []
        for index, segment in enumerate(segments):
            text = clean(segment.text)
            if text:
                parts.append(text)
                spans.append(
                    {
                        "segment_id": index,
                        "start": float(segment.start),
                        "end": float(segment.end),
                        "text": text,
                    }
                )
        return {
            "coverage": "processed",
            "text": " ".join(parts),
            "segments": spans,
            "language": getattr(info, "language", ""),
            "model": model_name,
        }
    except Exception as exc:
        return {"coverage": "failed", "text": "", "reason": str(exc)}
