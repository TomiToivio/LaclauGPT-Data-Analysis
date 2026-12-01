"""Dormant AI26 temporal evidence from ordered, locally decoded video samples."""

from __future__ import annotations

import json
import math
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..llm.base import ProviderError
from ..llm.multimodal import OllamaProvider, _ollama_chat_with_images
from ..llm.roihu_video import RoihuVideoProvider
from ..llm.structured_output import chat_structured
from ..prompt_library import load_prompt, prompt_provenance
from ..roihu_profile import enabled as roihu_enabled
from .shared import append_stage, model_run_metadata


class VideoProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temporal_observations: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    ] = Field(min_length=1)
    limitations: list[str]


def media_enabled(context) -> bool:
    """Only a literal boolean opt-in enables expensive AI26 media processing."""
    config = context.project_config
    if config.get("media_analysis_enabled") is not True:
        return False
    # The per-stage flags default to enabled only after overall media opt-in.
    return any(
        config.get(key, True) is True
        for key in ("frame_analysis_enabled", "video_analysis_enabled")
    )


def sample_video(path: Path, directory: Path) -> list[tuple[float, str]]:
    """Sample across the entire clip; never apply EP24's feed-scroll trim."""
    # Restrict the decoder to local files and the supported container formats.
    inputs = ["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm,avi"]
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            *inputs,
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    duration = float(json.loads(probe.stdout).get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("invalid video duration")
    samples = []
    # Six evenly spaced samples cover the clip without claiming audio coverage.
    for index in range(6):
        timestamp = duration * index / 6
        image = directory / f"sample-{index}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-ss",
                str(timestamp),
                *inputs,
                "-i",
                str(path),
                "-map",
                "0:v:0",
                "-frames:v",
                "1",
                "-vf",
                "scale=768:-2",
                "-y",
                str(image),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        if not image.is_file() or not image.stat().st_size:
            raise ValueError("video sample missing")
        samples.append((timestamp, str(image)))
    return samples


class OrderedImagesProvider:
    def __init__(self, provider, images):
        self.provider = provider
        self.images = tuple(images)

    def chat(self, request):
        request = replace(request, images=self.images)
        if isinstance(self.provider, OllamaProvider):
            return _ollama_chat_with_images(self.provider, request)
        return self.provider.chat(request)


def analyze_video(record, *, provider, context, model, allow_cloud_fallback=None):
    """Produce a distinct temporal proposal, retaining original source timestamps."""
    # Replace current observations on rerun; historical model runs stay intact.
    from ..tiktok_pilot import check_record

    check_record(record)
    record.intermediate.stage_outputs.pop("video_analysis", None)
    videos = [
        m for m in record.content.media_references if "video" in f"{m.kind} {m.media_type}".lower()
    ]
    if not videos:
        append_stage(record, "video_analysis", {"status": "not_applicable"})
        return
    system = load_prompt("multimodal.system", version="v2")
    native = roihu_enabled()
    version = "v2" if native else "v1"
    task = load_prompt("multimodal.video_analysis", version=version)
    for media in videos:
        path = Path(media.local_ref or "")
        if not path.is_file():
            append_stage(
                record, "video_analysis", {"status": "missing_media", "media_ref": media.ref}
            )
            continue
        try:
            with tempfile.TemporaryDirectory(prefix="ai26-video-") as tmp:
                if native:
                    times = []  # Native decoder sampling does not supply audited timestamps.
                    rendered = task.render()
                    video_provider = RoihuVideoProvider(path)
                else:
                    samples = sample_video(path, Path(tmp))
                    times = [time for time, _ in samples]
                    rendered = task.render(timestamps=json.dumps(times))
                    video_provider = OrderedImagesProvider(
                        provider, [image for _, image in samples]
                    )
                proposal, response = chat_structured(
                    video_provider,
                    VideoProposal,
                    model=model,
                    system_prompt=system.text,
                    user_prompt=rendered.text,
                    allow_cloud_fallback=allow_cloud_fallback,
                )
                meta = prompt_provenance(system, task, rendered=rendered)
                run = model_run_metadata(
                    context,
                    response,
                    meta,
                    prompt_version=f"video:{version}",
                    stage="video_analysis",
                )
                record.analysis.model_runs.append(run)
                append_stage(
                    record,
                    "video_analysis",
                    {
                        "status": "processed",
                        "media_ref": media.ref,
                        "timestamps_seconds": times,
                        "coverage": "native_video_decoder_no_audio"
                        if native
                        else "sampled_visual_only_no_audio",
                        "proposal": proposal.model_dump(),
                        "model_run": run,
                        **meta,
                    },
                )
        except (OSError, ValueError, ProviderError, subprocess.SubprocessError) as exc:
            append_stage(
                record,
                "video_analysis",
                {"status": "failed", "media_ref": media.ref, "error_type": type(exc).__name__},
            )
