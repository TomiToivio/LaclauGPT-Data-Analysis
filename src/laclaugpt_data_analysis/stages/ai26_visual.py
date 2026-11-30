"""Optional local-only AI26 observations from stills and ordered video samples."""

from __future__ import annotations

import json
import math
import os
import subprocess
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from ..canonical import FrameReference
from ..llm.structured_output import chat_structured
from ..modality_routing import _media_family
from .frame import analyze_frames
from .shared import PipelineContext

Observation = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)
]


class TemporalObservation(BaseModel):
    visible_change: Observation


class SampleProvider:
    def __init__(self, delegate, images):
        self.delegate = delegate
        self.images = tuple(map(str, images))

    def chat(self, request):
        from ..llm.multimodal import OllamaProvider, _ollama_chat_with_images

        request = replace(request, images=self.images)
        if isinstance(self.delegate, OllamaProvider):
            return _ollama_chat_with_images(self.delegate, request)
        return self.delegate.chat(request)


def _samples(path, directory):
    inputs = ["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm,avi"]
    result = subprocess.run(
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
        check=True,
        timeout=20,
    )
    duration = float(json.loads(result.stdout)["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("invalid duration")
    samples = []
    for i in range(4):
        timestamp = duration * i / 4
        image = Path(directory) / f"sample-{i}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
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
                "scale=640:640:force_original_aspect_ratio=decrease",
                "-y",
                str(image),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        if image.exists() and image.stat().st_size:
            samples.append((timestamp, image))
    return samples


def _observe_video(samples, provider, model):
    times = [time for time, _ in samples]
    proposal, response = chat_structured(
        SampleProvider(provider, [path for _, path in samples]),
        TemporalObservation,
        model=model,
        allow_cloud_fallback=False,
        system_prompt="Describe visible evidence only. Do not infer speech, intent or ideology.",
        user_prompt=f"Compare the ordered video samples at {times} seconds. Describe visible change.",
    )
    return {
        "status": "processed",
        "sample_seconds": times,
        "observation": proposal.model_dump(),
        "provider": response.provenance.to_dict(),
        "prompt_version": "ai26-video-v1",
    }


def media_flags():
    return {
        stage: os.getenv(f"LACLAUGPT_AI26_{stage.upper()}_ENABLED", "").lower()
        in {"true", "1", "yes", "on"}
        for stage in ("frame", "video")
    }


def observe_ai26_media(record, provider, model, context=None, entries=None):
    """Replace this run's observations, leaving the captured source intact."""
    outputs = record.intermediate.stage_outputs
    enabled = media_flags()
    for stage, active in enabled.items():
        outputs[f"ai26_{stage}"] = [] if active else [{"status": "disabled"}]
    record.intermediate.frame_analysis[:] = [
        item for item in record.intermediate.frame_analysis if "ai26_media_ref" not in item
    ]
    if not any(enabled.values()):
        return

    def add(stage, ref, samples, frame_id=None):
        rows = outputs[f"ai26_{stage}"]
        selected_model = os.getenv(f"LACLAUGPT_AI26_{stage.upper()}_MODEL") or model
        try:
            if stage == "video":
                result = _observe_video(samples, provider, selected_model)
            else:
                time, path = samples[0]
                frame = FrameReference(
                    id=frame_id or f"{ref}@{time:g}", timestamp_seconds=time, media_ref=ref
                )
                # Isolate the one-frame view so temporary JPEG paths never enter the record.
                view = record.model_copy(
                    update={"content": record.content.model_copy(update={"frames": [frame]})}
                )
                analyze_frames(
                    view,
                    provider=SampleProvider(provider, [path]),
                    context=context or PipelineContext(),
                    codebook_entries=entries or [],
                    model=selected_model,
                    prompt_version="ai26-frame-v2",
                    project_profile="ai26",
                    allow_cloud_fallback=False,
                )
                item = record.intermediate.frame_analysis[-1]
                item["ai26_media_ref"] = ref
                analysis = item["analysis"]
                description = " ".join(analysis["denotation"] + analysis["scene_and_participants"])
                result = {
                    "status": "processed",
                    "sample_seconds": [time],
                    "observation": {
                        "description": description,
                        "visible_text": " ".join(analysis["visible_text"]),
                    },
                    "provider": item["model_run"],
                    "prompt_version": item["prompt_version"],
                }
        except Exception as exc:
            result = {"status": "failed", "error": type(exc).__name__}
        rows.append({"media_ref": ref, **result})

    media_paths = {
        media.ref or media.url or media.local_ref: media.local_ref
        for media in record.content.media_references
    }
    stills = {
        (frame.media_ref, frame.timestamp_seconds): frame.id for frame in record.content.frames
    }
    for media in record.content.media_references:
        family = _media_family(media)
        ref = media.ref or media.url or media.local_ref
        if family == "image" and (ref, 0.0) not in stills:
            stills[(ref, 0.0)] = None
        if family != "video":
            continue
        path = Path(media.local_ref or "")
        if not path.is_file():
            for stage, active in enabled.items():
                if active:
                    outputs[f"ai26_{stage}"].append({"media_ref": ref, "status": "missing_media"})
            continue
        with TemporaryDirectory() as directory:
            try:
                samples = _samples(path.resolve(), directory)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                for stage, active in enabled.items():
                    if active:
                        outputs[f"ai26_{stage}"].append(
                            {"media_ref": ref, "status": "failed", "error": type(exc).__name__}
                        )
                continue
            if enabled["frame"]:
                for sample in samples:
                    add("frame", ref, [sample])
            if enabled["video"] and len(samples) >= 2:
                add("video", ref, samples)
            for stage, minimum in (("frame", 1), ("video", 2)):
                if enabled[stage] and len(samples) < minimum:
                    outputs[f"ai26_{stage}"].append(
                        {"media_ref": ref, "status": "insufficient_samples"}
                    )
    if enabled["frame"]:
        for (ref, time), frame_id in stills.items():
            path = Path(media_paths.get(ref) or ref or "")
            if path.is_file():
                add("frame", ref, [(time, path)], frame_id)
            else:
                outputs["ai26_frame"].append({"media_ref": ref, "status": "missing_media"})
    for stage in enabled:
        if not outputs[f"ai26_{stage}"]:
            outputs[f"ai26_{stage}"] = [{"status": "not_applicable"}]


def visual_observations(record):
    return [
        {
            "stage": stage,
            "media_ref": row["media_ref"],
            "sample_seconds": row["sample_seconds"],
            "observation": row["observation"],
        }
        for stage in ("frame", "video")
        for row in record.intermediate.stage_outputs.get(f"ai26_{stage}", [])
        if row.get("status") == "processed"
    ]
