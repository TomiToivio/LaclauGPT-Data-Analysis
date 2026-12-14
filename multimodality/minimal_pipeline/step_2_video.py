"""Step 2 of the minimal Multimodality stage: describe the whole video (#905).

The step is a description, not an interpretation. It sends the model exactly the evidence
Step 1 produced — the one keyframe, the timestamped transcript, the metadata and the main
text — and asks for a chronological account detailed enough for Step 4 to work from.

Sending one frame plus a transcript rather than the video stream is the deliberate
simplification of #905: it runs on every provider the project uses (including text-first
local models), it costs one image, and it keeps the evidence the model saw auditable.
What it cannot see, the description must say it cannot see.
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

PROMPT_FILE = "02_video_description.md"


def build_user_prompt(payload: dict[str, Any]) -> str:
    """Assemble only the material that exists; no empty sections, no invented context."""
    source = payload.get("source") or {}
    sections: list[str] = [
        "SOURCE\n"
        + json.dumps(
            {
                "source_url": source.get("source_url"),
                "project_id": source.get("project_id"),
                "platform": source.get("platform"),
                "captured_at": source.get("captured_at"),
                "language": source.get("language"),
                "duration_s": source.get("duration_s"),
                "modes_present": source.get("modes_present"),
                "modes_missing": source.get("modes_missing"),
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
    if payload.get("text"):
        sections.append(f"MAIN TEXT / CAPTION\n{payload['text']}")
    transcript = (payload.get("transcript") or {}).get("text") or ""
    if transcript:
        sections.append(
            "TIMESTAMPED TRANSCRIPT (the only evidence of what was said; timestamps are the "
            f"transcript's own)\n{transcript}"
        )
    else:
        reason = (payload.get("transcript") or {}).get("reason") or "not available"
        sections.append(f"TRANSCRIPT\nNone. ({reason}) Do not analyse speech.")
    keyframe = payload.get("keyframe") or {}
    if payload.get("keyframe_path"):
        sections.append(
            "KEYFRAME\nOne attached frame, extracted at "
            f"{keyframe.get('actual_at_s')}s (requested {keyframe.get('requested_at_s')}s). "
            "It is the only pixel evidence available; everything else about the video's "
            "appearance is not observable to you."
        )
    else:
        sections.append("KEYFRAME\nNone. Describe no visual detail.")
    sections.append("TASK\nWrite the Step 2 whole-video description for this artefact.")
    return "\n\n---\n\n".join(sections)


def describe(
    payload: dict[str, Any],
    config: providers.ProviderConfig,
    *,
    complete=providers.complete,
) -> tuple[str | None, dict[str, Any]]:
    """Return the readable description, or ``None`` with the reason it was skipped."""
    source = payload.get("source") or {}
    if source.get("media_type") != "video":
        return None, {"status": "skipped", "reason": "not a video"}
    if config.skip_media:
        return None, {"status": "skipped", "reason": "this host does not run media stages"}
    keyframe_path = payload.get("keyframe_path") or ""
    images = (keyframe_path,) if keyframe_path and Path(keyframe_path).is_file() else ()
    if not images:
        return None, {"status": "skipped", "reason": "no keyframe was extracted"}
    system = shared.load_prompt(PROMPT_FILE)
    text, provenance = complete(
        config,
        system=system,
        user=build_user_prompt(payload),
        images=images,
        model=config.vision_model,
    )
    prompt_id, prompt_sha = shared.prompt_identity(PROMPT_FILE)
    return text, {
        "status": "ok",
        **provenance,
        "prompt_id": prompt_id,
        "prompt_sha256": prompt_sha,
        "keyframe_supplied": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal Step 2: whole-video description")
    parser.add_argument("--payload", required=True, help="Step 1 payload JSON")
    parser.add_argument("--provider", help="ollama_local | vllm | ollama_cloud | qwen_cloud")
    parser.add_argument("--host", help="laskin | noopunk | roihu | localhost")
    parser.add_argument("--model", help="Override the vision model")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    config = providers.resolve(args.provider, host=args.host, vision_model=args.model)
    text, meta = describe(payload, config)
    if text is None:
        print(json.dumps(meta, ensure_ascii=False))
        return 0
    shared.write_text(Path(args.output), text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
