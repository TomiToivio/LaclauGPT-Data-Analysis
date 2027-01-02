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
import time
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError
from urllib.request import Request, urlopen

#: Localhost default, because the phase-1 deployment target is this machine first. A hosted endpoint is an
#: environment variable away, and deliberately not a fallback: a run must never silently reach the internet.
DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_MODEL = "qwen3.8-flash"

#: The three roles phase 1 asks a model to play, and the legacy model each one corresponded to in
#: LaclauGPT-Multimodal-Analysis. Through this API all three are served by the same multimodal model unless a
#: role is overridden, because the endpoint accepts an image, a video and plain text on the same model id:
#:
#:   role    legacy (Ollama / vLLM)                       API default
#:   image   qwen3-vl:8b-instruct-q4_K_M                  qwen3.8-flash
#:   video   Qwen/Qwen3-VL-8B-Instruct                    qwen3.8-flash
#:   text    qwen3.8:27b                                  qwen3.8-flash
#:
#: Kept as three names rather than one because a deployment may serve them from different models, and a run must
#: be able to say which model wrote the image description and which wrote the analysis.
ROLE_ENV = (
    ("image", "LACLAUGPT_IMAGE_MODEL"),
    ("video", "LACLAUGPT_VIDEO_MODEL"),
    ("text", "LACLAUGPT_TEXT_MODEL"),
)


def models_from_env() -> dict[str, str]:
    """One model id per role: a role-specific variable, then the shared ones, then the default."""
    shared = (
        os.environ.get("LACLAUGPT_LLM_MODEL")
        or os.environ.get("LACLAUGPT_QWENCLOUD_MODEL")
        or os.environ.get("DASHSCOPE_MODEL")
        or DEFAULT_MODEL
    )
    resolved: dict[str, str] = {}
    for role, variable in ROLE_ENV:
        resolved[role] = os.environ.get(variable) or shared
    return resolved


DEFAULT_TIMEOUT_SECONDS = 300
#: Completion budget per call. The analysis step writes a long structured description, and 2 048 tokens
#: is not enough for a 12 000-character source: measured on a real AI26 document the model produced
#: 4 151 characters and stopped at ``finish_reason=length``, so the run failed with everything it had
#: written thrown away. Raise it per deployment with ``LACLAUGPT_PHASE1_MAX_TOKENS``.
DEFAULT_MAX_TOKENS = 4096
#: 20 MiB of source video becomes ~27 MiB of base64 before the JSON envelope. Above that most gateways
#: reject the request, and a clear error here beats a 413 after a long upload.
DEFAULT_MAX_MEDIA_BYTES = 20 * 1024 * 1024

#: QwenCloud/DashScope occasionally answers an inline base64 image with a transient HTTP 400 whose body says
#: "Download multimodal file timed out"; the same request succeeds when retried (issue #1044). The body is
#: read only to classify the error — it is never put in the exception message, which could echo corpus text.
RETRYABLE_HTTP_BODY = "Download multimodal file timed out"
HTTP_RETRY_ATTEMPTS = 3
HTTP_RETRY_BACKOFF_SECONDS = (1.5, 4.0)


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
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    max_media_bytes: int = DEFAULT_MAX_MEDIA_BYTES,
    retry_attempts: int = HTTP_RETRY_ATTEMPTS,
    retry_backoff_seconds: tuple[float, ...] = HTTP_RETRY_BACKOFF_SECONDS,
) -> str:
    """Call only the configured endpoint; never fall back to another provider.

    ``media_kind`` is ``"image"``, ``"video"`` or ``None``. The prompt is always delivered: as the user
    message's text for a text-only call, and as the text content part beside the media otherwise.
    """
    if media_kind is None:
        # Text-only evidence goes as a plain string, not as a content-parts array. An array is the
        # OpenAI multimodal shape and many otherwise OpenAI-compatible servers reject it outright:
        # the local gpu-scheduler answers
        #   400 json: cannot unmarshal array into Go struct field .ChatRequest.messages.content of type string
        # so every text-only step failed against the very endpoint this deployment runs, while the
        # fake-model tests stayed green. Measured on a real AI26 document (#675).
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": evidence},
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
    # Qwen3 hybrid models spend completion budget on hidden reasoning by default. The
    # discourse step needs the written answer inside max_tokens, not a truncation at
    # finish_reason=length; NooPunk runs in non-thinking mode unless deliberately overridden.
    if model.casefold().startswith("qwen"):
        enabled = os.environ.get("LACLAUGPT_QWEN_ENABLE_THINKING", "0").strip().lower()
        payload["enable_thinking"] = enabled in {"1", "true", "yes", "on"}
    # Local Ollama thinking models (gemma4:e2b/e4b) put their reasoning in a separate
    # `reasoning` field that still consumes max_tokens through the OpenAI-compat /v1
    # endpoint: measured 2026-12-21, gemma4:e2b returned content='' and
    # finish_reason=length at max_tokens=16384, which phase 2 records as a truncation
    # ValueError. `reasoning_effort: "none"` disables it and returns the written answer.
    # Opt-in so remote OpenAI-compatible providers see no unexpected field.
    reasoning_effort = os.environ.get("LACLAUGPT_LLM_REASONING_EFFORT", "").strip().lower()
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    request = Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    attempt = 0
    while True:
        attempt += 1
        try:
            with urlopen(request, timeout=timeout) as response:  # noqa: S310 - explicit user endpoint
                body = json.load(response)
            break
        except HTTPError as exc:
            # The status and reason are diagnosis; the response body is not, because a provider may echo the
            # prompt back in it, and a prompt contains corpus text. "HTTP 401 Unauthorized" is the whole fix.
            # The one exception is classification (issue #1044): QwenCloud answers an inline base64 image with
            # a transient 400 "Download multimodal file timed out", and retrying the same request succeeds.
            transient = False
            if exc.code == 400:
                try:
                    transient = RETRYABLE_HTTP_BODY in exc.read(4096).decode("utf-8", "replace")
                except OSError:
                    transient = False
            if transient and attempt < retry_attempts:
                time.sleep(retry_backoff_seconds[min(attempt - 1, len(retry_backoff_seconds) - 1)])
                continue
            raise RuntimeError(f"Model endpoint failed: HTTP {exc.code} {exc.reason}") from None
        except (OSError, ValueError) as exc:
            # A connection error's message carries the host and port ("[Errno 111] Connection refused"), which is
            # how an operator learns the endpoint is down rather than slow. No response body reaches this branch.
            raise RuntimeError(f"Model endpoint failed: {type(exc).__name__}: {exc}") from None

    choices = body.get("choices") if isinstance(body, dict) else None
    if not choices:
        # Seen for real: a gateway answering 200 in Ollama's native /api/chat shape (`message`, `done`).
        # Reporting "KeyError" sends the reader to the wrong place; the endpoint is the wrong one.
        raise RuntimeError(
            "Model endpoint returned no `choices`: it does not speak the OpenAI chat-completions shape "
            "(an Ollama /api/chat reply looks like `message`/`done`). Point base_url at an "
            "OpenAI-compatible endpoint."
        )
    choice = choices[0]
    answer = (choice.get("message") or {}).get("content")
    if choice.get("finish_reason") == "length":
        raise ValueError(
            f"Model response truncated at max_tokens={max_tokens} (finish_reason=length); "
            "raise LACLAUGPT_PHASE1_MAX_TOKENS (or LACLAUGPT_MAX_TOKENS) or use a non-thinking model."
        )
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError(
            f"Empty model response: empty answer (finish_reason={choice.get('finish_reason')!r})"
        )
    return answer


def endpoint_identity_from_env() -> tuple[str, str]:
    """Resolve the effective endpoint and model for inference and provenance."""
    base_url = (
        os.environ.get("LACLAUGPT_VIDEO_BASE_URL")
        or os.environ.get("LACLAUGPT_LLM_BASE_URL")
        # The provider name this deployment specifies for NooPunk AI26 analysis (`LACLAUGPT_QWENCLOUD_*`).
        # Reading it here as well as in the wrapper means a direct `analysis/run.py` with only the
        # canonical variables reaches Qwen Cloud instead of silently falling through to the localhost
        # default, which answers nothing and reports "Connection refused" (#240, measured 2026-12-08).
        or os.environ.get("LACLAUGPT_QWENCLOUD_BASE_URL")
        # The reference snippet's spelling: the same endpoint, named the way the working example names it.
        or os.environ.get("DASHSCOPE_BASE_URL")
        or DEFAULT_BASE_URL
    )
    model = (
        os.environ.get("LACLAUGPT_VIDEO_MODEL")
        or os.environ.get("LACLAUGPT_LLM_MODEL")
        or os.environ.get("DASHSCOPE_MODEL")
        or DEFAULT_MODEL
    )
    return base_url, model


def endpoint_models_from_env() -> dict[str, str]:
    """The per-role model ids, for provenance and for tests that must not guess."""
    return models_from_env()


def endpoint_analyze_from_env(
    *, identity: tuple[str, str] | None = None
) -> Callable[[str, str], str]:
    """The pipeline's ``analyze(prompt, media) -> str``, configured from the environment.

    ``media`` is a path to an image or a video, or a block of source text. The kind is decided by suffix,
    which is the same rule step 1 uses when it materialises media; a text block never ends in ``.mp4``.
    """
    base_url, model = identity or endpoint_identity_from_env()
    role_models = models_from_env()
    max_tokens = int(
        os.environ.get("LACLAUGPT_PHASE1_MAX_TOKENS")
        or os.environ.get("LACLAUGPT_MAX_TOKENS")
        or DEFAULT_MAX_TOKENS
    )
    api_key = (
        os.environ.get("LACLAUGPT_VIDEO_API_KEY")
        or os.environ.get("LACLAUGPT_LLM_API_KEY")
        or os.environ.get("LACLAUGPT_QWENCLOUD_API_KEY")
        or os.environ.get("DASHSCOPE_API_KEY")
        or ""
    )
    timeout = int(os.environ.get("LACLAUGPT_VIDEO_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    max_bytes = (
        int(os.environ.get("LACLAUGPT_VIDEO_MAX_MB", DEFAULT_MAX_MEDIA_BYTES // (1024 * 1024)))
        * 1024
        * 1024
    )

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
        # `None` means "no media": that is the analysis role. An image or a video keeps its own model id, so a
        # deployment can serve keyframes from a vision model and the final analysis from a text model.
        role = kind or "text"
        return analyze_endpoint(
            prompt,
            media,
            base_url=base_url,
            model=role_models.get(role, model),
            api_key=api_key,
            media_kind=kind,
            max_tokens=max_tokens,
            timeout=timeout,
            max_media_bytes=max_bytes,
        )

    return analyze
