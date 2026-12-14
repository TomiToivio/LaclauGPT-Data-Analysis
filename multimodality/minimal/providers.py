"""Provider settings for the minimal Multimodality stage (#905).

Four deployments, one OpenAI-compatible request shape, no implicit fallback:

====================  ==========================  ==============================  ==========================
provider              where                       default base URL                 default models
====================  ==========================  ==============================  ==========================
``ollama_local``      Laskin, Roihu, a laptop     ``http://127.0.0.1:11434/v1``   ``gemma4:12b`` / ``qwen3-vl:8b``
``vllm``              CSC Roihu GH200 (job-local)  ``http://127.0.0.1:8000/v1``    ``Qwen/Qwen3-VL-8B-Instruct``
``ollama_cloud``      Ollama Cloud                ``https://ollama.com/v1``       ``gemma4:31b-cloud``
``qwen_cloud``        NooPunk (DashScope)         ``…/compatible-mode/v1``        ``qwen3.8-flash``
====================  ==========================  ==============================  ==========================

The text model answers Steps 2–5; the vision model answers Steps 2–3, which attach
the single keyframe. ``skip_media`` in the host presets marks the machines that must
not run the image/video steps at all: Laskin skips multimodal posts by policy, and
naming that here keeps the routing rule visible instead of leaving it to a wrapper.

A missing credential or an unreachable endpoint is an error, never a silent switch to
another provider (AGENTS.md). Values come from the environment, never from a file that
could be committed, and nothing here logs a key.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_TIMEOUT_SECONDS = 300
PROVIDER_NAMES = ("ollama_local", "vllm", "ollama_cloud", "qwen_cloud")

#: One row per deployment. ``env`` names the variables that override the row; the
#: fallbacks are the ones the repository already uses for that host (docs/AI26_NOOPUNK_ANALYSIS.md,
#: docs/ROIHU_EP24_MODELS.md, config/machines/laskin.yaml), so a run on a known machine
#: needs no new configuration.
PRESETS: dict[str, dict[str, Any]] = {
    "ollama_local": {
        "base_url": "http://127.0.0.1:11434/v1",
        "api_key": "ollama",
        "text_model": "gemma4:12b",
        "vision_model": "qwen3-vl:8b",
        "base_url_env": ("LACLAUGPT_OLLAMA_BASE_URL", "OLLAMA_HOST"),
        "api_key_env": ("LACLAUGPT_OLLAMA_API_KEY", "OLLAMA_API_KEY"),
    },
    "vllm": {
        "base_url": "http://127.0.0.1:8000/v1",
        "api_key": "vllm",
        "text_model": "Qwen/Qwen3-VL-8B-Instruct",
        "vision_model": "Qwen/Qwen3-VL-8B-Instruct",
        "base_url_env": ("LACLAUGPT_VLLM_BASE_URL", "VLLM_BASE_URL"),
        "api_key_env": ("LACLAUGPT_VLLM_API_KEY", "VLLM_API_KEY"),
    },
    "ollama_cloud": {
        "base_url": "https://ollama.com/v1",
        "api_key": "",
        "text_model": "gemma4:31b-cloud",
        "vision_model": "gemma4:31b-cloud",
        "base_url_env": ("LACLAUGPT_OLLAMA_CLOUD_BASE_URL", "OLLAMA_CLOUD_BASE_URL"),
        "api_key_env": ("LACLAUGPT_OLLAMA_CLOUD_API_KEY", "OLLAMA_API_KEY"),
    },
    "qwen_cloud": {
        "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "api_key": "",
        "text_model": "qwen3.8-flash",
        "vision_model": "qwen3.8-flash",
        "base_url_env": ("LACLAUGPT_QWENCLOUD_BASE_URL", "DASHSCOPE_BASE_URL"),
        "api_key_env": ("LACLAUGPT_QWENCLOUD_API_KEY", "DASHSCOPE_API_KEY"),
    },
}

#: Which provider each known machine runs, and whether media work belongs there at all.
HOST_PRESETS: dict[str, dict[str, Any]] = {
    "laskin": {"provider": "ollama_local", "skip_media": True},
    "noopunk": {"provider": "qwen_cloud", "skip_media": False},
    "roihu": {"provider": "vllm", "skip_media": False},
    "localhost": {"provider": "ollama_local", "skip_media": False},
}


class ProviderConfigError(ValueError):
    """The requested provider cannot be used honestly (unknown name, missing key)."""


class ProviderRequestError(RuntimeError):
    """The endpoint refused or failed the request."""


@dataclass(frozen=True)
class ProviderConfig:
    """One resolved deployment: where to send the request and which models answer."""

    name: str
    base_url: str
    api_key: str
    text_model: str
    vision_model: str
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    skip_media: bool = False

    @property
    def endpoint(self) -> str:
        return f"{self.base_url.rstrip('/')}/chat/completions"


def _first_env(names: tuple[str, ...]) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def resolve(
    name: str | None = None,
    *,
    host: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    text_model: str | None = None,
    vision_model: str | None = None,
    timeout_seconds: int | None = None,
) -> ProviderConfig:
    """Resolve one provider from an explicit name, a host preset, or the environment.

    ``--host`` only *suggests* a provider: it changes the default, and an unknown host is
    an error rather than a guess. Nothing falls back from one provider to another.
    """
    host_row = {}
    if host:
        key = host.strip().lower()
        if key not in HOST_PRESETS:
            raise ProviderConfigError(
                f"unknown host {host!r}; known hosts are {', '.join(sorted(HOST_PRESETS))}"
            )
        host_row = HOST_PRESETS[key]
    selected = (
        (
            name
            or host_row.get("provider")
            or os.environ.get("LACLAUGPT_MM_PROVIDER")
            or "ollama_local"
        )
        .strip()
        .lower()
    )
    if selected not in PRESETS:
        raise ProviderConfigError(
            f"unknown provider {selected!r}; choose one of {', '.join(PROVIDER_NAMES)}"
        )
    row = PRESETS[selected]
    resolved_base = (base_url or _first_env(row["base_url_env"]) or str(row["base_url"])).rstrip(
        "/"
    )
    # Ollama's OLLAMA_HOST is conventionally host:port without a scheme or /v1 suffix.
    if selected == "ollama_local" and "://" not in resolved_base:
        resolved_base = "http://" + resolved_base
    if not resolved_base.endswith("/v1"):
        resolved_base = resolved_base + "/v1"
    resolved_key = (
        api_key if api_key is not None else (_first_env(row["api_key_env"]) or str(row["api_key"]))
    )
    timeout = (
        timeout_seconds
        or int(os.environ.get("LACLAUGPT_MM_TIMEOUT", "0") or 0)
        or (DEFAULT_TIMEOUT_SECONDS)
    )
    config = ProviderConfig(
        name=selected,
        base_url=resolved_base,
        api_key=resolved_key,
        text_model=text_model or os.environ.get("LACLAUGPT_MM_TEXT_MODEL", "") or row["text_model"],
        vision_model=vision_model
        or os.environ.get("LACLAUGPT_MM_VISION_MODEL", "")
        or row["vision_model"],
        timeout_seconds=timeout,
        skip_media=bool(host_row.get("skip_media", False)),
    )
    if not config.api_key:
        key_names = " or ".join(row["api_key_env"])
        raise ProviderConfigError(f"provider {selected!r} needs a credential: set {key_names}")
    return config


def _image_part(path: str | Path) -> dict[str, Any]:
    suffix = Path(path).suffix.lower()
    mime = {
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix, "image/jpeg")
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}}


def build_content(user_prompt: str, images: tuple[str, ...] = ()) -> str | list[dict[str, Any]]:
    """The OpenAI-compatible user content: text alone, or the keyframe plus text."""
    if not images:
        return user_prompt
    parts: list[dict[str, Any]] = [_image_part(image) for image in images]
    parts.append({"type": "text", "text": user_prompt})
    return parts


def complete(
    config: ProviderConfig,
    *,
    system: str,
    user: str,
    images: tuple[str, ...] = (),
    model: str | None = None,
    max_tokens: int = 4096,
) -> tuple[str, dict[str, Any]]:
    """Send one chat completion; return the answer text and the provenance to record.

    The provenance names the provider, the model that was requested and the endpoint,
    because a result is not reproducible without knowing where it was produced.
    """
    resolved_model = model or (config.vision_model if images else config.text_model)
    body: dict[str, Any] = {
        "model": resolved_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": build_content(user, images)},
        ],
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }
    if config.name == "qwen_cloud":
        # Qwen3 hybrid models spend completion budget on hidden reasoning, which truncates
        # a readable analysis at finish_reason=length (AGENTS.md).
        body["enable_thinking"] = False

    request = urllib.request.Request(
        config.endpoint,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout_seconds) as response:
            payload: dict[str, Any] = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise ProviderRequestError(
            f"{config.name} refused the request (HTTP {exc.code}): {detail}"
        ) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ProviderRequestError(
            f"{config.name} endpoint unreachable ({type(exc).__name__})"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ProviderRequestError(f"{config.name} returned a body that is not JSON") from exc

    if isinstance(payload, dict) and payload.get("error"):
        message = str(payload["error"])[:300]
        raise ProviderRequestError(f"{config.name} error: {message}")
    try:
        answer = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderRequestError(f"{config.name} returned an unexpected response shape") from exc
    if not isinstance(answer, str) or not answer.strip():
        raise ProviderRequestError(f"{config.name} returned an empty completion")
    provenance = {
        "provider": config.name,
        "model": resolved_model,
        "endpoint": config.base_url,
        "modal": "image" if images else "text",
        "finish_reason": str(payload["choices"][0].get("finish_reason") or ""),
    }
    return answer.strip(), provenance
