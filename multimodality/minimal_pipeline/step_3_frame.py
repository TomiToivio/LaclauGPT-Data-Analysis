"""Step 3 of the minimal Multimodality stage: describe the one frame (#905).

One image, in, one description out. The frame is either the keyframe Step 1 extracted or
an image attached to the post; nothing else is looked at.

Why the step does not receive the Step 2 description by default: the frame read is the
independent pixel evidence in this pipeline, and a model told what the video was about
will find it in the picture. The runner passes ``--with-video-context`` only when a
researcher wants that cross-check, and the record then says the context was supplied.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from multimodality.minimal_pipeline import providers, shared

PROMPT_FILE = "03_frame_description.md"
CONTEXT_LIMIT = 4000


def build_user_prompt(
    payload: dict[str, Any], *, video_context: str = "", timestamp_label: str = ""
) -> str:
    """Assemble the frame's own material, plus an optional bounded context digest."""
    source = payload.get("source") or {}
    keyframe = payload.get("keyframe") or {}
    sections = [
        "FRAME IDENTITY\n"
        + json.dumps(
            {
                "source_url": source.get("source_url"),
                "project_id": source.get("project_id"),
                "media_type": source.get("media_type"),
                "timestamp": timestamp_label
                or f"t={keyframe.get('actual_at_s')}s (requested {keyframe.get('requested_at_s')}s)",
                "language": source.get("language"),
            },
            ensure_ascii=False,
            indent=2,
        )
    ]
    if payload.get("metadata"):
        sections.append(
            "METADATA\n" + json.dumps(payload["metadata"], ensure_ascii=False, indent=2)
        )
    if payload.get("title"):
        sections.append(f"TITLE\n{payload['title']}")
    if video_context:
        digest = video_context[:CONTEXT_LIMIT]
        sections.append(
            "CONTEXT FROM THE WHOLE-VIDEO DESCRIPTION (supplied for cross-checking only; "
            "the image is the evidence, this is not)\n" + digest
        )
    sections.append(
        "TASK\nDescribe this single frame. Do not describe motion, speech, music or editing."
    )
    return "\n\n---\n\n".join(sections)


def describe(
    payload: dict[str, Any],
    config: providers.ProviderConfig,
    *,
    video_context: str = "",
    timestamp_label: str = "",
    complete=providers.complete,
) -> tuple[str | None, dict[str, Any]]:
    """Return the readable frame description, or ``None`` with the skip reason."""
    if config.skip_media:
        return None, {"status": "skipped", "reason": "this host does not run media stages"}
    image_path = payload.get("keyframe_path") or ""
    if not image_path or not Path(image_path).is_file():
        return None, {"status": "skipped", "reason": "no image or keyframe available"}
    system = shared.load_prompt(PROMPT_FILE)
    text, provenance = complete(
        config,
        system=system,
        user=build_user_prompt(
            payload, video_context=video_context, timestamp_label=timestamp_label
        ),
        images=(image_path,),
        model=config.vision_model,
    )
    prompt_id, prompt_sha = shared.prompt_identity(PROMPT_FILE)
    return text, {
        "status": "ok",
        **provenance,
        "prompt_id": prompt_id,
        "prompt_sha256": prompt_sha,
        "video_context_supplied": bool(video_context),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal Step 3: single-frame description")
    parser.add_argument("--payload", required=True, help="Step 1 payload JSON")
    parser.add_argument("--image", help="Override: an image attached to the post")
    parser.add_argument("--with-video-context", help="Optional Step 2 output, for a cross-check")
    parser.add_argument("--provider", help="ollama_local | vllm | ollama_cloud | qwen_cloud")
    parser.add_argument("--host", help="laskin | noopunk | roihu | localhost")
    parser.add_argument("--model", help="Override the vision model")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    if args.image:
        payload["keyframe_path"] = args.image
    context = shared.read_text(args.with_video_context) if args.with_video_context else ""
    config = providers.resolve(args.provider, host=args.host, vision_model=args.model)
    text, meta = describe(payload, config, video_context=context)
    if text is None:
        print(json.dumps(meta, ensure_ascii=False))
        return 0
    shared.write_text(Path(args.output), text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
