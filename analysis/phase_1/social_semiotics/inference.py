"""Explicit OpenAI-compatible text, image and native-video inference adapter."""

import base64
import json
import mimetypes
from pathlib import Path
from urllib.request import Request, urlopen


def analyze_endpoint(
    prompt: str,
    evidence: str,
    *,
    base_url: str,
    model: str,
    api_key: str = "",
    media_kind: str | None = None,
) -> str:
    """Call only the configured endpoint; never fall back to another provider."""
    content = [{"type": "text", "text": evidence if not media_kind else "Describe the media."}]
    if media_kind:
        mime = mimetypes.guess_type(evidence)[0] or (
            "image/jpeg" if media_kind == "image" else "video/mp4"
        )
        encoded = base64.b64encode(Path(evidence).read_bytes()).decode("ascii")
        kind = f"{media_kind}_url"
        content.append({"type": kind, kind: {"url": f"data:{mime};base64,{encoded}"}})
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": content},
        ],
        "temperature": 0.1,
        "max_tokens": 2048,
    }
    request = Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    try:
        with urlopen(request, timeout=300) as response:  # noqa: S310 - explicit user endpoint
            choice = json.load(response)["choices"][0]
    except (OSError, ValueError, KeyError, IndexError) as exc:
        # Never persist provider response bodies or credentials in checkpoint errors.
        raise RuntimeError(f"Model endpoint failed: {type(exc).__name__}") from None
    answer = choice["message"]["content"]
    if choice.get("finish_reason") == "length" or not isinstance(answer, str) or not answer.strip():
        raise ValueError("Empty or truncated model response")
    return answer
