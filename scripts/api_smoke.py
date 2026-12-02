#!/usr/bin/env python3
"""One video call to the multimodal endpoint, exactly as the working example writes it.

Tomi's reference snippet, made re-runnable: base64-encode a clip, send it as a `video_url` data URL beside the
instruction in the same user message, print the reply and the token usage. It is the quickest way to answer
"is the model reachable from this machine" without involving phase 1.

    export DASHSCOPE_API_KEY=…            # or LACLAUGPT_VIDEO_API_KEY
    export DASHSCOPE_BASE_URL=…           # or LACLAUGPT_VIDEO_BASE_URL (defaults to localhost)
    python scripts/api_smoke.py clip.mp4 "Describe this video chronologically."

No credential is written anywhere; the key is read from the environment only.
"""

from __future__ import annotations

import argparse
import base64
import os
import sys
from pathlib import Path

DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_MODEL = "qwen3.8-flash"


def resolve(name: str, fallback: str) -> str:
    """Accept both spellings: the reference snippet's and the package's."""
    return (
        os.environ.get(f"DASHSCOPE_{name}") or os.environ.get(f"LACLAUGPT_VIDEO_{name}") or fallback
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("prompt", nargs="?", default="Describe this video chronologically.")
    parser.add_argument("--model", default=os.environ.get("LACLAUGPT_VIDEO_MODEL") or DEFAULT_MODEL)
    parser.add_argument("--max-tokens", type=int, default=2048)
    args = parser.parse_args(argv)

    if not args.video.is_file():
        print(f"no such file: {args.video}", file=sys.stderr)
        return 2
    api_key = resolve("API_KEY", "")
    if not api_key:
        print(
            "set DASHSCOPE_API_KEY (or LACLAUGPT_VIDEO_API_KEY): the key is read from the environment only",
            file=sys.stderr,
        )
        return 2

    try:
        from openai import OpenAI
    except ImportError:
        print(
            "the openai client is not installed here; install it with: uv pip install --python .venv/bin/python openai",
            file=sys.stderr,
        )
        return 2

    client = OpenAI(api_key=api_key, base_url=resolve("BASE_URL", DEFAULT_BASE_URL))
    video = base64.b64encode(args.video.read_bytes()).decode("ascii")
    response = client.chat.completions.create(
        model=args.model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "video_url", "video_url": {"url": f"data:video/mp4;base64,{video}"}},
                    {"type": "text", "text": args.prompt},
                ],
            }
        ],
        max_tokens=args.max_tokens,
    )
    print(response.choices[0].message.content)
    print(response.usage, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
