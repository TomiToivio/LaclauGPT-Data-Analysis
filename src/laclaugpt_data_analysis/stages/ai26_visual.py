"""Optional local-only AI26 observations from stills and ordered video samples."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from ..canonical import FrameReference, MediaReference
from ..llm.multimodal import FrameAwareProvider
from ..modality_routing import _media_family
from ..roihu_profile import model_for
from .frame import analyze_frames
from .video import analyze_video, media_enabled, sample_video


def observe_ai26_media(record, provider, model, context, entries=None):
    """Replace this run's observations, leaving the captured source intact."""
    outputs = record.intermediate.stage_outputs
    active = media_enabled(context)
    enabled = {
        stage: active and context.project_config.get(f"{stage}_analysis_enabled", True) is True
        for stage in ("frame", "video")
    }
    outputs.pop("video_analysis", None)
    for stage in enabled:
        outputs.pop(f"{stage}_analysis_skipped", None)
        if not enabled[stage]:
            outputs[f"{stage}_analysis_skipped"] = [{"status": "disabled"}]
    for stage, active in enabled.items():
        outputs[f"ai26_{stage}"] = [] if active else [{"status": "disabled"}]
    record.intermediate.frame_analysis.clear()
    if not any(enabled.values()):
        return

    if enabled["video"]:
        analyze_video(
            record,
            provider=provider,
            context=context,
            model=model_for("video", os.getenv("LACLAUGPT_AI26_VIDEO_MODEL") or model),
            allow_cloud_fallback=False,
        )
        outputs["ai26_video"] = [
            {
                "status": row["status"],
                "media_ref": row.get("media_ref"),
                **(
                    {
                        "sample_seconds": row["timestamps_seconds"],
                        **({"coverage": row["coverage"]} if row.get("coverage") == "native_video_decoder_no_audio" else {}),
                        "observation": {
                            "visible_change": " ".join(row["proposal"]["temporal_observations"])
                        },
                        "limitations": row["proposal"]["limitations"],
                    }
                    if row["status"] == "processed"
                    else {}
                ),
            }
            for row in outputs["video_analysis"]
        ]
    if not enabled["frame"]:
        return

    def observe_frame(ref, time, path, frame_id=None):
        """Analyze one sampled image and append its observation or failure."""
        rows = outputs["ai26_frame"]
        selected_model = model_for("frame", os.getenv("LACLAUGPT_AI26_FRAME_MODEL") or model)
        try:
            frame = FrameReference(
                id=frame_id or f"{ref}@{time:g}", timestamp_seconds=time, media_ref=ref
            )
            # Isolate the one-frame view so temporary JPEG paths never enter the record.
            view = record.model_copy(
                update={
                    "content": record.content.model_copy(update={"frames": [frame]}),
                    "intermediate": record.intermediate.model_copy(update={"frame_analysis": []}),
                }
            )
            analyze_frames(
                view,
                provider=FrameAwareProvider(
                    provider, [frame], [MediaReference(ref=ref, local_ref=str(path))]
                ),
                context=context,
                codebook_entries=entries or [],
                model=selected_model,
                prompt_version="ai26-frame-v2",
                project_profile="ai26",
                allow_cloud_fallback=False,
            )
            item = view.intermediate.frame_analysis[-1]
            record.intermediate.frame_analysis.append(item)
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
            outputs["ai26_frame"].append({"media_ref": ref, "status": "missing_media"})
            continue
        try:
            with TemporaryDirectory() as directory:
                for time, sample_path in sample_video(path.resolve(), Path(directory)):
                    observe_frame(ref, time, sample_path)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            outputs["ai26_frame"].append(
                {"media_ref": ref, "status": "failed", "error": type(exc).__name__}
            )
    for (ref, time), frame_id in stills.items():
        path = Path(media_paths.get(ref) or ref or "")
        if not path.is_file():
            outputs["ai26_frame"].append({"media_ref": ref, "status": "missing_media"})
            continue
        try:
            from PIL import Image

            with Image.open(path) as image:
                image.verify()
        except (ImportError, OSError, ValueError, SyntaxError) as exc:
            outputs["ai26_frame"].append(
                {"media_ref": ref, "status": "failed", "error": type(exc).__name__}
            )
            continue
        observe_frame(ref, time, path, frame_id)
    skipped = [row for row in outputs["ai26_frame"] if row["status"] != "processed"]
    if skipped:
        outputs["frame_analysis_skipped"] = skipped
    for stage in enabled:
        if not outputs[f"ai26_{stage}"]:
            outputs[f"ai26_{stage}"] = [{"status": "not_applicable"}]


def visual_observations(record):
    """Return only successful observations as context for the summary model."""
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
