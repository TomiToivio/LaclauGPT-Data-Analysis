"""Step 1 of the minimal Multimodality stage: one keyframe, one transcript (#905).

Everything the later steps can use as evidence is produced here, once, cheaply:

* a **transcript** of the video or audio track (Qwen Cloud ASR on the ``qwen_cloud``
  provider, or a transcript file the researcher supplies — a local-only study supplies
  its own, because the ASR backend is a cloud service);
* **one keyframe**, extracted at the first second by default: at that point the video's
  own opening design is still on screen, which is exactly what Step 3 describes;
* the metadata, the main text and the mode ledger: what was present, and what is
  missing, so that "no sound" and "we forgot to listen" never look the same.

Nothing is downloaded and no model is called here beyond ASR.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from multimodality.minimal_pipeline import shared

ALL_MODES = (
    "speech",
    "writing",
    "image",
    "moving_image",
    "layout",
    "gesture",
    "face",
    "sound",
    "music",
    "voice_quality",
)

Transcriber = Callable[[str], dict[str, Any]]
FrameExtractor = Callable[[Path, float, Path], tuple[Path, float]]


def _run(command: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, check=True, timeout=timeout)  # noqa: S603


def probe_duration(path: str | Path) -> float | None:
    """Duration in seconds from ffprobe, or ``None`` when it cannot be read."""
    binary = shutil.which("ffprobe")
    if not binary or not Path(path).is_file():
        return None
    try:
        result = _run(
            [binary, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)]
        )
        return float(json.loads(result.stdout.decode("utf-8"))["format"]["duration"])
    except (subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def extract_keyframe(
    video: str | Path, at_seconds: float, destination: str | Path
) -> tuple[Path, float]:
    """Extract exactly one frame at ``at_seconds``; return its path and the actual position.

    ``ffmpeg -ss`` before ``-i`` seeks on the keyframe before the requested position and
    decodes forward, so the returned frame can be slightly late. The caller records the
    requested position, and this function reports the position ffmpeg sought to.
    """
    binary = shutil.which("ffmpeg")
    if not binary:
        raise RuntimeError("ffmpeg is required to extract a keyframe")
    video_path = Path(video)
    if not video_path.is_file():
        raise FileNotFoundError(f"media file not found: {video_path}")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            binary,
            "-nostdin",
            "-v",
            "error",
            "-ss",
            f"{max(0.0, float(at_seconds)):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-y",
            str(destination),
        ]
    )
    if not destination.is_file() or destination.stat().st_size == 0:
        raise RuntimeError("keyframe extraction produced no file")
    return destination, max(0.0, float(at_seconds))


def qwen_cloud_transcriber(media_path: str) -> dict[str, Any]:
    """Transcribe with the existing Qwen Cloud ASR adapter (#436), no new stack."""
    from multimodality.qwencloud import transcribe_audio

    transcription = transcribe_audio(media_path)
    return {
        "text": transcription.as_readable_text(),
        "model": transcription.model,
        "backend": "qwen_cloud",
    }


def preprocess(
    material: shared.Material,
    out_dir: Path,
    *,
    keyframe_at: float = 1.0,
    transcribe: Transcriber | None = None,
    extract_frame: FrameExtractor = extract_keyframe,
    allow_cloud_asr: bool = True,
) -> dict[str, Any]:
    """Produce the Step 1 payload: transcript, keyframe and the mode ledger."""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    media = Path(material.media_path) if material.media_path else None
    if media is not None and not media.is_file():
        media = None

    transcript: dict[str, Any] = {
        "text": "",
        "backend": "unavailable",
        "reason": "no media supplied",
    }
    if material.transcript_path:
        supplied = shared.read_text(material.transcript_path)
        if supplied:
            transcript = {"text": supplied, "backend": "supplied", "reason": ""}
    elif media is not None and material.media_type in {"video", "audio"}:
        if transcribe is None:
            transcript = {
                "text": "",
                "backend": "unavailable",
                "reason": "no transcriber configured for this provider",
            }
        elif not allow_cloud_asr:
            transcript = {
                "text": "",
                "backend": "unavailable",
                "reason": "cloud ASR not authorised for this run",
            }
        else:
            try:
                transcript = transcribe(str(media))
            except Exception as exc:  # noqa: BLE001 - a failed ASR must not kill the record
                transcript = {
                    "text": "",
                    "backend": "failed",
                    "reason": type(exc).__name__,
                }

    keyframe: dict[str, Any] = {"requested_at_s": keyframe_at, "actual_at_s": None, "sha256": ""}
    keyframe_path: Path | None = None
    if media is not None and material.media_type == "video":
        target = folder / "keyframe.jpg"
        try:
            keyframe_path, actual = extract_frame(media, keyframe_at, target)
            keyframe = {
                "requested_at_s": keyframe_at,
                "actual_at_s": actual,
                "sha256": shared.sha256_file(keyframe_path),
            }
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            keyframe["reason"] = type(exc).__name__
    elif media is not None and material.media_type == "image":
        keyframe_path = media
        keyframe = {
            "requested_at_s": 0.0,
            "actual_at_s": 0.0,
            "sha256": shared.sha256_file(media),
            "supplied_image": True,
        }

    duration = (
        probe_duration(media)
        if media is not None and material.media_type in {"video", "audio"}
        else None
    )
    present, missing = mode_ledger(
        material, transcript=transcript, keyframe=keyframe_path is not None
    )

    payload: dict[str, Any] = {
        "source": material.source_block(duration_s=duration, present=present, missing=missing),
        "title": material.title,
        "text": material.text,
        "metadata": material.metadata,
        "transcript": transcript,
        "keyframe": keyframe,
        "keyframe_path": str(keyframe_path) if keyframe_path else "",
        "duration_s": duration,
        "created_at": shared.now_iso(),
    }
    return payload


def mode_ledger(
    material: shared.Material, *, transcript: dict[str, Any], keyframe: bool
) -> tuple[list[str], list[str]]:
    """Which modes this item actually realises, and which it does not.

    A mode is present only when evidence for it exists. Text without media is text-only;
    a video whose ASR failed has no speech evidence even though it has a soundtrack.
    """
    present: list[str] = []
    missing: list[str] = []
    if material.text.strip() or material.title.strip() or material.metadata:
        present.append("writing")
    if transcript.get("text"):
        present.append("speech")
    if keyframe:
        present.append("image")
    if material.media_type == "video":
        present.append("moving_image")
        if not transcript.get("text"):
            missing.append("speech")
        if not keyframe:
            missing.append("image")
    elif material.media_type == "audio":
        present.append("sound")
        if not transcript.get("text"):
            missing.append("speech")
    for mode in ALL_MODES:
        if mode not in present and mode not in missing:
            missing.append(mode)
    return present, missing


def render_readable(payload: dict[str, Any]) -> str:
    """The human-readable Step 1 document: what evidence exists, and what does not."""
    source = payload["source"]
    lines = [
        "# Step 1 — preprocessed material",
        "",
        f"- source_url: {source['source_url']}",
        f"- project: {source.get('project_id') or 'unknown'}"
        f" | platform: {source.get('platform') or 'unknown'}"
        f" | media: {source.get('media_type')}",
        f"- duration_s: {source.get('duration_s') if source.get('duration_s') is not None else 'unknown'}",
        f"- modes present: {', '.join(source.get('modes_present') or []) or 'none'}",
        f"- modes missing: {', '.join(source.get('modes_missing') or []) or 'none'}",
        "",
    ]
    if payload.get("title"):
        lines += ["## Title", "", payload["title"], ""]
    if payload.get("text"):
        lines += ["## Main text", "", payload["text"], ""]
    if payload.get("metadata"):
        lines += [
            "## Metadata",
            "",
            "```json",
            json.dumps(payload["metadata"], ensure_ascii=False, indent=2),
            "```",
            "",
        ]
    transcript = payload.get("transcript") or {}
    lines.append("## Transcript")
    lines.append("")
    if transcript.get("text"):
        lines += [transcript["text"], ""]
    else:
        lines += [f"No usable transcript ({transcript.get('reason') or 'unknown reason'}).", ""]
    keyframe = payload.get("keyframe") or {}
    lines.append("## Keyframe")
    lines.append("")
    if payload.get("keyframe_path"):
        lines.append(
            f"One frame at {keyframe.get('actual_at_s')}s (requested "
            f"{keyframe.get('requested_at_s')}s), sha256 {str(keyframe.get('sha256'))[:16]}…"
        )
    else:
        lines.append(f"No keyframe ({keyframe.get('reason') or 'not produced'}).")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal Step 1: keyframe and transcript")
    parser.add_argument("--media", help="Authorised local video/audio/image file")
    parser.add_argument("--media-type", choices=("video", "audio", "image", "text_only"))
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--project-id", default="")
    parser.add_argument("--text", default="")
    parser.add_argument("--metadata", help="Path to a JSON metadata file")
    parser.add_argument("--transcript", help="Path to an existing transcript (local-only studies)")
    parser.add_argument("--keyframe-at", type=float, default=1.0)
    parser.add_argument("--out", required=True, help="Output directory for this item")
    parser.add_argument(
        "--json", action="store_true", help="Print the payload instead of the document"
    )
    args = parser.parse_args(argv)

    metadata = {}
    if args.metadata:
        metadata = json.loads(Path(args.metadata).read_text(encoding="utf-8"))
    material = shared.Material.from_dict(
        {
            "source_url": args.source_url,
            "project_id": args.project_id,
            "text": args.text,
            "metadata": metadata,
            "media_path": args.media or "",
            "media_type": args.media_type or "",
            "transcript_path": args.transcript or "",
        }
    )
    payload = preprocess(
        material,
        Path(args.out),
        keyframe_at=args.keyframe_at,
        transcribe=qwen_cloud_transcriber if args.media else None,
    )
    shared.write_json(Path(args.out) / "step_1_payload.json", payload)
    document = render_readable(payload)
    shared.write_text(Path(args.out) / "step_1_preprocess.md", document)
    print(json.dumps(payload, ensure_ascii=False) if args.json else document)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
