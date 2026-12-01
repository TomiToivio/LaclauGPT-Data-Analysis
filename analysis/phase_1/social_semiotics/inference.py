"""Explicit OpenAI-compatible text, image and native-video inference adapter.

The video call shape is the one that is known to work against a Qwen-style multimodal endpoint, taken
from a working localhost invocation:

```json
{"model": "…",
 "messages": [{"role": "user", "content": [
     {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,…"}},
     {"type": "text", "text": "<the step's prompt>"}]}],
 "max_tokens": 2048}
```

Two things about that shape matter, and one of them was wrong here before:

* the media and the instruction travel in the **same user message**, media first — video endpoints
  commonly read a single user turn and ignore a system message, so a prompt placed in `system` is a
  prompt the model never sees;
* the video is inlined as a base64 data URL, which means request size grows by 4/3 of the file, so the
  size has to be bounded before the request is built rather than by the gateway timing out.

The endpoint, model and key are configuration, never constants: `endpoint_analyze_from_env()` reads them
from `LACLAUGPT_*` variables so the same package runs against localhost and against a hosted deployment
without a code change.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
from pathlib import Path
from typing import Callable
from urllib.request import Request, urlopen

#: Localhost default, because the phase-1 deployment target is this machine first. A hosted endpoint is an
#: environment variable away, and deliberately not a fallback: a run must never silently reach the internet.
DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_MODEL = "qwen3.8-flash"
DEFAULT_TIMEOUT_SECONDS = 300
#: The analysis step is asked for a detailed, sectioned description; 2048 tokens cuts it off mid-sentence and
#: the adapter then refuses the reply as truncated — correctly, but the budget was the cause, not the model.
DEFAULT_MAX_TOKENS = 2048
#: 20 MiB of source video becomes ~27 MiB of base64 before the JSON envelope. Above that most gateways
#: reject the request, and a clear error here beats a 413 after a long upload.
DEFAULT_MAX_MEDIA_BYTES = 20 * 1024 * 1024


def _data_url(path: str, media_kind: str) -> str:
    mime = mimetypes.guess_type(path)[0] or ("image/jpeg" if media_kind == "image" else "video/mp4")
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def analyze_endpoint(
    prompt: str,
    evidence: str,
    *,
    base_url: str,
    model: str,
    api_key: str = "",
    media_kind: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    max_media_bytes: int = DEFAULT_MAX_MEDIA_BYTES,
) -> str:
    """Call only the configured endpoint; never fall back to another provider.

    ``media_kind`` is ``"image"``, ``"video"`` or ``None``. The prompt is always delivered: as the user
    message's text for a text-only call, and as the text content part beside the media otherwise.
    """
    if media_kind is None:
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": [{"type": "text", "text": evidence}]},
        ]
    else:
        media_path = Path(evidence)
        size = media_path.stat().st_size
        if size > max_media_bytes:
            raise ValueError(
                f"{media_kind} is {size} bytes, above the {max_media_bytes}-byte limit for an inlined "
                "data URL; shorten the clip or raise LACLAUGPT_VIDEO_MAX_MB deliberately"
            )
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": f"{media_kind}_url",
                        f"{media_kind}_url": {"url": _data_url(str(media_path), media_kind)},
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ]

    payload = {"model": model, "messages": messages, "temperature": 0.1, "max_tokens": max_tokens}
    request = Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:  # noqa: S310 - explicit user endpoint
            choice = json.load(response)["choices"][0]
    except (OSError, ValueError, KeyError, IndexError) as exc:
        # Never persist provider response bodies or credentials in checkpoint errors.
        raise RuntimeError(f"Model endpoint failed: {type(exc).__name__}") from None
    answer = choice["message"]["content"]
    if choice.get("finish_reason") == "length":
        # Naming the budget matters: "truncated" alone sends the reader looking at the prompt, when the fix is
        # usually a token limit that was set for a short description and reused for a long analysis.
        raise ValueError(
            f"Model response was cut off at the {max_tokens}-token limit; raise LACLAUGPT_MAX_TOKENS for this step"
        )
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Model returned an empty response")
    return answer


def endpoint_analyze_from_env() -> Callable[[str, str], str]:
    """The pipeline's ``analyze(prompt, media) -> str``, configured from the environment.

    ``media`` is a path to an image or a video, or a block of source text. The kind is decided by suffix,
    which is the same rule step 1 uses when it materialises media; a text block never ends in ``.mp4``.
    """
    base_url = (
        os.environ.get("LACLAUGPT_VIDEO_BASE_URL")
        or os.environ.get("LACLAUGPT_LLM_BASE_URL")
        or DEFAULT_BASE_URL
    )
    model = (
        os.environ.get("LACLAUGPT_VIDEO_MODEL")
        or os.environ.get("LACLAUGPT_LLM_MODEL")
        or DEFAULT_MODEL
    )
    api_key = (
        os.environ.get("LACLAUGPT_VIDEO_API_KEY") or os.environ.get("LACLAUGPT_LLM_API_KEY") or ""
    )
    timeout = int(os.environ.get("LACLAUGPT_VIDEO_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    max_bytes = (
        int(os.environ.get("LACLAUGPT_VIDEO_MAX_MB", DEFAULT_MAX_MEDIA_BYTES // (1024 * 1024)))
        * 1024
        * 1024
    )
    max_tokens = int(os.environ.get("LACLAUGPT_MAX_TOKENS", DEFAULT_MAX_TOKENS))

    media_suffixes = {
        "video": {".mp4", ".mov", ".webm", ".mkv", ".avi"},
        "image": {".jpg", ".jpeg", ".png", ".webp", ".gif"},
    }

    def analyze(prompt: str, media: str) -> str:
        # `media` is a path for media steps and the assembled source text for the analysis step. Only a short
        # string with a media suffix is treated as a path: calling Path() on a page of text is how a text-only
        # item would become a file error instead of an analysis.
        kind = None
        if media and len(media) < 4096:
            suffix = Path(media).suffix.lower()
            kind = next(
                (name for name, suffixes in media_suffixes.items() if suffix in suffixes), None
            )
        return analyze_endpoint(
            prompt,
            media,
            base_url=base_url,
            model=model,
            api_key=api_key,
            media_kind=kind,
            max_tokens=max_tokens,
            timeout=timeout,
            max_media_bytes=max_bytes,
        )

    return analyze
