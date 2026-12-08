"""Run one Phase 1 multimodality stage against a real artefact and validate its JSON (#228).

The four stage prompts are useless if nothing can execute them. This runner is the smallest thing
that executes one: load the stage prompt, send the artefact, require JSON back, validate it against
the stage's part of the shared schema, and write the result.

    python multimodality/mm_run_stage.py --stage 1 --video clip.mp4 \
        --transcript preprocessed.md --out stage1.json

    python multimodality/mm_run_stage.py --stage 3 --video clip.mp4 \
        --context stage1.json --out stage3.json

Stage 1 needs the artefact. Stages 2–4 need the artefact plus the previous stage's JSON as context,
because they are not asked to re-describe it. Nothing is written to Mongo or FalkorDB here: storage
is `mm_store`, called deliberately, after review.

Exit codes: 0 validated and written; 2 the model returned something the schema rejects (the raw
reply is saved next to the output for inspection); 3 credentials or transport failure.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jsonschema

from multimodality import qwencloud

PROMPT_DIR = Path(__file__).parent / "system_prompts"
SCHEMA_PATH = Path(__file__).parent / "schemas" / "mm_analysis_v1.json"
STAGE_PROMPTS = {
    1: "mm_stage1_description.md",
    2: "mm_stage2_actors_affect.md",
    3: "mm_stage3_semiotic_resources.md",
    4: "mm_stage4_multimodal_discourse.md",
}
STAGE_KEYS = {
    1: "stage1_description",
    2: "stage2_actors_affect",
    3: "stage3_semiotic_resources",
    4: "stage4_multimodal_discourse",
}


class StageError(RuntimeError):
    """A stage could not produce a valid payload."""


def load_prompt(stage: int) -> str:
    path = PROMPT_DIR / STAGE_PROMPTS[stage]
    if not path.is_file():
        raise StageError(f"prompt not found: {path}")
    return path.read_text(encoding="utf-8")


def _stage_ref(stage: int) -> str:
    return {1: "stage1", 2: "stage2", 3: "stage3", 4: "stage4"}[stage]


def validate_stage(stage: int, payload: dict[str, Any]) -> None:
    root = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    schema = {"$ref": f"#/$defs/{_stage_ref(stage)}", "$defs": root["$defs"]}
    jsonschema.validate(payload, schema)


def build_context(
    *, transcript: Path | None, metadata: Path | None, text: str, previous: Path | None
) -> str:
    parts: list[str] = []
    if transcript and transcript.is_file():
        parts.append("## Supplied transcript\n\n" + transcript.read_text(encoding="utf-8").strip())
    if metadata and metadata.is_file():
        raw = metadata.read_text(encoding="utf-8").strip()
        try:
            parts.append(
                "## Supplied metadata (JSON)\n\n"
                + json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
            )
        except json.JSONDecodeError:
            parts.append("## Supplied metadata\n\n" + raw)
    if text:
        parts.append("## Supplied main text\n\n" + text.strip())
    if previous and previous.is_file():
        parts.append(
            "## Previous stage output (JSON)\n\n" + previous.read_text(encoding="utf-8").strip()
        )
    parts.append("Return only the JSON object required by the system prompt.")
    return "\n\n".join(parts)


def extract_json(reply: str) -> dict[str, Any]:
    """Take the first JSON object out of a model reply, tolerating code fences."""
    cleaned = reply.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        cleaned = cleaned.rsplit("```", 1)[0]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise StageError("the reply contains no JSON object")
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise StageError(f"the reply is not valid JSON: {exc}") from exc


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Run one Phase 1 multimodality stage and validate its JSON."
    )
    ap.add_argument("--stage", type=int, choices=sorted(STAGE_PROMPTS), required=True)
    ap.add_argument("--video", type=Path, help="video or audio artefact (stages 1-4)")
    ap.add_argument("--image", type=Path, help="still image artefact")
    ap.add_argument("--transcript", type=Path)
    ap.add_argument("--metadata", type=Path)
    ap.add_argument("--context", type=Path, help="previous stage JSON")
    ap.add_argument("--text", default="")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--raw-out", type=Path, help="where to keep the raw reply (default: <out>.raw.txt)"
    )
    args = ap.parse_args()

    if not args.video and not args.image:
        print("error: --video or --image is required", file=sys.stderr)
        return 3
    if args.video and not args.video.is_file():
        print(f"error: artefact not found: {args.video}", file=sys.stderr)
        return 3
    if args.image and not args.image.is_file():
        print(f"error: artefact not found: {args.image}", file=sys.stderr)
        return 3

    prompt = load_prompt(args.stage)
    context = build_context(
        transcript=args.transcript, metadata=args.metadata, text=args.text, previous=args.context
    )

    try:
        if args.image:
            reply = qwencloud.chat_image(args.image, system_prompt=prompt, user_prompt=context)
        else:
            reply = qwencloud.chat_video(args.video, system_prompt=prompt, user_prompt=context)
    except qwencloud.QwenCloudError as exc:
        print(f"error: model call failed: {exc}", file=sys.stderr)
        return 3

    raw_path = args.raw_out or args.out.with_suffix(args.out.suffix + ".raw.txt")
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(reply, encoding="utf-8")

    try:
        payload = extract_json(reply)
        validate_stage(args.stage, payload)
    except (StageError, jsonschema.ValidationError) as exc:
        print(f"error: stage {args.stage} output rejected: {exc}", file=sys.stderr)
        print(f"raw reply kept at {raw_path}", file=sys.stderr)
        return 2

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"stage {args.stage}: validated -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
