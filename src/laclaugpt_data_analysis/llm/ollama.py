"""Ollama provider implementation behind the neutral LLMProvider boundary.

Behaviour migrated from the monolith's ``llm.py``:

- mode resolution: explicit local/cloud/external/auto configuration wins;
- deployment aliases such as ``local-ollama`` and ``ollama-cloud`` are normalized;
- an explicit provider host wins, then ``OLLAMA_HOST``, then the documented
  ``LACLAUGPT_LLM_ENDPOINT`` runtime setting;
- local -> cloud fallback is forbidden by default and must be explicitly
  authorised per call or via ``LLM_ALLOW_CLOUD_FALLBACK=1``;
- thinking-mode budget burn on structured output is disabled unless
  ``OLLAMA_THINK`` opts in;
- deterministic sampling defaults keep analysis runs reproducible.

The ``ollama`` package is imported lazily: importing this module never touches
the network and works without ``ollama`` installed.
"""

from __future__ import annotations

import logging
import os
import platform
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from laclaugpt_data_analysis.llm.base import (
    ChatRequest,
    LLMCallProvenance,
    LLMEmptyResponseError,
    LLMNotScheduledError,
    LLMResponse,
    ProviderError,
    TransientProviderError,
    empty_response_retries,
    merge_options,
)

logger = logging.getLogger(__name__)

_TRUNCATION_REASONS = {"length", "max_tokens", "max_token", "token_limit"}

#: Ollama's way of saying "I answered before the model was resident". No token was produced,
#: so this is the scheduler refusing rather than a generation that came out blank (#885).
_UNSCHEDULED_REASON = "load"

LLM_MODE_ENV = "LLM_MODE"
LLM_MODE_ENV_ALIASES = ("LACLAUGPT_LLM_MODE", "LACLAUGPT_OLLAMA_MODE")
LLM_HOST_ENV = "OLLAMA_HOST"
LLM_ENDPOINT_ENV_ALIAS = "LACLAUGPT_LLM_ENDPOINT"
LLM_CLOUD_ENV = "LLM_CLOUD_MODEL"
LLM_LOCAL_MODEL_ENV = "LLM_LOCAL_MODEL"
LLM_ALLOW_CLOUD_FALLBACK_ENV = "LLM_ALLOW_CLOUD_FALLBACK"
LLM_LOCAL_MIN_VRAM_GB = float(os.environ.get("LLM_LOCAL_MIN_VRAM_GB", "16"))
LLM_DEFAULT_LOCAL = "gemma4:e4b"
LLM_DEFAULT_CLOUD = "gemma4:31b-cloud"
_CAPABLE_HOST_MARKERS = os.environ.get("LACLAUGPT_GPU_HOST_MARKERS", "roihu,gpu,workstation").split(
    ","
)
_LOCAL_ENDPOINTS = {"", "127.0.0.1", "localhost", "::1"}
_TRUE_VALUES = {"1", "true", "yes", "on"}
_MODE_ALIASES = {
    "": "",
    "auto": "auto",
    "local": "local",
    "local-ollama": "local",
    "cloud": "cloud",
    "ollama-cloud": "cloud",
    "external": "external",
    "qwen-cloud": "external",
}


def normalize_llm_mode(value: str | None) -> str:
    """Normalize documented deployment/provider mode spellings."""
    raw = (value or "").strip().casefold()
    try:
        return _MODE_ALIASES[raw]
    except KeyError as exc:
        allowed = ", ".join(sorted(value for value in _MODE_ALIASES if value))
        raise ValueError(f"LLM mode must be one of: {allowed}") from exc


def configured_llm_modes() -> list[tuple[str, str]]:
    """Return all explicitly configured mode variables after normalization."""
    configured: list[tuple[str, str]] = []
    for name in (LLM_MODE_ENV, *LLM_MODE_ENV_ALIASES):
        if name in os.environ and os.environ[name].strip():
            configured.append((name, normalize_llm_mode(os.environ[name])))
    return configured


def resolve_llm_host(explicit: str | None = None) -> str:
    """Resolve one Ollama endpoint consistently across every runtime path.

    Precedence: explicit argument, then the **project-scoped** documented
    ``LACLAUGPT_LLM_ENDPOINT`` setting, then the machine-global native
    ``OLLAMA_HOST``. Empty values are ignored.

    The project-scoped setting deliberately outranks the native variable. The
    AI26 deployment documents a dedicated endpoint, and an ambient
    ``OLLAMA_HOST`` (another tool, a stale export, a machine default) must not
    silently redirect the run to a different Ollama server than the one named in
    the configuration.
    """
    if explicit is not None and explicit.strip():
        return explicit.strip()
    endpoint = os.environ.get(LLM_ENDPOINT_ENV_ALIAS, "").strip()
    if endpoint:
        return endpoint
    return os.environ.get(LLM_HOST_ENV, "").strip()


def publish_llm_host(explicit: str | None = None) -> str:
    """Publish the resolved endpoint to ``OLLAMA_HOST``.

    A stale native value must not survive next to a different resolved endpoint:
    since the project-scoped ``LACLAUGPT_LLM_ENDPOINT`` takes precedence, child
    processes that read ``OLLAMA_HOST`` directly would otherwise talk to a
    different server than this process. An explicit argument keeps the original
    conservative behaviour of never overriding an existing native value.
    """
    host = resolve_llm_host(explicit)
    if not host:
        return host
    native = os.environ.get(LLM_HOST_ENV, "").strip()
    if explicit is not None and explicit.strip():
        if not native:
            os.environ[LLM_HOST_ENV] = host
        return host
    if native != host:
        os.environ[LLM_HOST_ENV] = host
    return host


def _endpoint_hostname(endpoint: str) -> str:
    if not endpoint:
        return ""
    parsed = urlparse(endpoint if "://" in endpoint else f"http://{endpoint}")
    return (parsed.hostname or "").casefold()


def _external_endpoint(endpoint: str) -> bool:
    return _endpoint_hostname(endpoint) not in _LOCAL_ENDPOINTS


def _looks_cloud(model: str | None) -> bool:
    return bool(model) and (model.endswith("-cloud") or model.endswith(":cloud"))


FALLBACK_MODELS_ENV = "LACLAUGPT_LLM_FALLBACK_MODELS"


def _local_fallback_models(primary: str) -> list[str]:
    """Smaller local models to try when the primary local model fails (#302).

    Ordered as configured, de-duplicated, never the primary itself. The caller still refuses any candidate
    that looks like a cloud model: this path exists to keep work on the host, not to move it off.
    """
    raw = os.environ.get(FALLBACK_MODELS_ENV, "") or ""
    seen: set[str] = set()
    out: list[str] = []
    for part in raw.split(","):
        name = part.strip()
        if not name or name == primary or name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def _detected_vram_gb() -> float:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return 0.0
    if result.returncode:
        return 0.0
    sizes = []
    for line in result.stdout.splitlines():
        try:
            sizes.append(float(line.strip()) / 1024)
        except ValueError:
            continue
    return max(sizes, default=0.0)


def _capable_local_machine() -> bool:
    hostname = platform.node().casefold()
    if any(marker in hostname for marker in _CAPABLE_HOST_MARKERS):
        return True
    if os.environ.get("SLURM_JOB_GPUS"):
        return True
    return _detected_vram_gb() >= LLM_LOCAL_MIN_VRAM_GB


def resolve_endpoint(model_hint: str | None = None) -> tuple[str, str]:
    """Resolve ``(mode, model)`` for a call. Never performs network I/O itself."""
    configured_modes = configured_llm_modes()
    mode_env = configured_modes[0][1] if configured_modes else ""
    host = resolve_llm_host()
    if mode_env in ("", "auto"):
        if host and _external_endpoint(host):
            mode = "external"
        elif _capable_local_machine():
            mode = "local"
        else:
            probe = probe_host(host)
            vram = (probe or {}).get("vram_gb", 0) or 0
            mode = "local" if vram >= LLM_LOCAL_MIN_VRAM_GB else "cloud"
    else:
        mode = mode_env
    if mode == "external" and not host:
        raise ValueError("external Ollama mode requires OLLAMA_HOST or LACLAUGPT_LLM_ENDPOINT")
    if model_hint and model_hint.casefold() == "auto":
        model_hint = None
    configured = (
        os.environ.get("LACLAUGPT_LLM_MODEL")
        or os.environ.get("LACLAUGPT_OLLAMA_MODEL")
        or os.environ.get("OLLAMA_MODEL")
    )
    from ..roihu_profile import enabled as roihu_enabled

    if (
        roihu_enabled()
        and model_hint
        and model_hint != "auto"
        and mode == "local"
        and not _looks_cloud(model_hint)
    ):
        return mode, model_hint
    if mode == "cloud":
        model = (
            configured
            or (model_hint if _looks_cloud(model_hint) else None)
            or os.environ.get(LLM_CLOUD_ENV)
            or LLM_DEFAULT_CLOUD
        )
    else:
        model = (
            configured
            or (model_hint if not _looks_cloud(model_hint) else None)
            or os.environ.get(LLM_LOCAL_MODEL_ENV)
            or LLM_DEFAULT_LOCAL
        )
    return mode, model


def describe_routing(model_hint: str | None = None) -> str:
    mode, model = resolve_endpoint(model_hint)
    host = resolve_llm_host() or "default endpoint"
    if mode == "cloud":
        return f"cloud Ollama via {host} (weak-GPU machine) -> {model}"
    if mode == "external":
        return f"external Ollama at {host} -> {model}"
    return f"local Ollama at {host} -> {model}"


def _is_ollama_cloud_host(endpoint: str) -> bool:
    """Whether an endpoint is Ollama's hosted cloud service.

    Matches the parsed hostname against the ``ollama.com`` domain, so a crafted
    host such as ``evil.example/?next=ollama.com`` cannot cause the API key to be
    attached. Subdomains are accepted; lookalikes are not.
    """
    hostname = _endpoint_hostname(endpoint)
    return hostname == "ollama.com" or hostname.endswith(".ollama.com")


def _client(host: str | None = None):
    """Build an Ollama client lazily; requires the optional dependency."""
    try:
        import ollama
    except ImportError as exc:  # pragma: no cover
        raise ProviderError(
            "the ollama package is required for the Ollama provider; "
            "install laclaugpt-data-analysis[ollama] or use a mock provider"
        ) from exc
    host = resolve_llm_host(host)
    kwargs: dict[str, Any] = {"host": host} if host else {}
    api_key = os.environ.get("OLLAMA_API_KEY", "").strip()
    # Only the hosted Ollama cloud gets the credential, and only after the
    # endpoint's hostname is parsed. A substring test on the raw endpoint would
    # attach the bearer token to any URL that merely contains the domain, which
    # is a credential-leak vector.
    if api_key and _is_ollama_cloud_host(host):
        kwargs["headers"] = {"Authorization": f"Bearer {api_key}"}
    return ollama.Client(**kwargs)


def probe_host(host: str = "") -> dict[str, Any] | None:
    """Probe a host's reachability and VRAM. Returns None when unreachable."""
    try:
        client = _client(host)
        if hasattr(client, "heartbeat"):
            client.heartbeat()
        vram = 0
        try:
            props = client._request("GET", "/api/gpu") if hasattr(client, "_request") else None
            if props and isinstance(props, (list, dict)):
                items = props if isinstance(props, list) else [props]
                for item in items:
                    vram += int(item.get("vram", 0) or 0) / 1024
        except Exception:
            pass
        return {"ok": True, "vram_gb": vram}
    except Exception as exc:
        logger.debug("Ollama probe failed for %s: %s", host or "default", exc)
        return None


def model_digest(model: str) -> str:
    """Model build digest for provenance ('' when unavailable)."""
    try:
        client = _client()
        info = client.show(model)
        digest = getattr(info, "digest", "") or ""
        if not digest and isinstance(info, dict):
            digest = str(info.get("digest", "") or "")
        return str(digest)
    except Exception as exc:
        logger.debug("model digest unavailable for %s: %s", model, exc)
        return ""


def _response_value(response: Any, name: str, default: Any = None) -> Any:
    """Read a field from either Ollama's mapping or its typed response object."""
    if isinstance(response, dict):
        return response.get(name, default)
    return getattr(response, name, default)


def _content(response: Any) -> str:
    message = _response_value(response, "message", {})
    if isinstance(message, dict):
        value = message.get("content", "")
    else:
        value = getattr(message, "content", "")
    return value if isinstance(value, str) else ""


@dataclass(frozen=True)
class Completion:
    """One completed provider exchange, after the blank-answer retry."""

    response: Any
    content: str
    finish_reason: str
    truncated: bool
    attempts: int


def complete_with_empty_retry(send: Callable[[], Any], *, label: str = "") -> Completion:
    """Call ``send`` until it returns usable content, then return the completion.

    A 200 response with empty or whitespace-only content is not an answer. Ollama does
    return these — local Qwen models did so routinely in the multimodal pipeline — and the
    old code returned them as normal text, so a stage could checkpoint and cache an empty
    analysis as a success (issue #372, upstream #236/#274). Retries are bounded and
    reported through :class:`Completion`; when they are exhausted this raises
    :class:`LLMEmptyResponseError` so the worker retries or terminalises the record.

    One blank shape is not a generation at all: ``done_reason: "load"`` means the endpoint
    answered before it scheduled the model, so no token was ever produced. That is raised
    immediately as :class:`LLMNotScheduledError` (a provider-capacity condition) instead of
    burning the empty-response retries, because waiting again cannot make a scheduler load
    the model (issue #885).

    A *truncated* response is returned as-is: the budget ladder, not a retry, is the
    correct response to a length stop.
    """
    retries = empty_response_retries()
    attempts = 0
    for attempt in range(1, retries + 2):
        attempts = attempt
        response = send()
        content = _content(response)
        finish_reason = str(_response_value(response, "done_reason", "") or "")
        truncated = finish_reason.casefold() in _TRUNCATION_REASONS
        if content.strip() or truncated:
            return Completion(response, content, finish_reason, truncated, attempts)
        if finish_reason.casefold() == _UNSCHEDULED_REASON:
            logger.warning(
                "model_not_scheduled model=%s finish_reason=%s; the endpoint answered "
                "without running the model",
                label or "unknown",
                finish_reason,
            )
            raise LLMNotScheduledError(
                "model not scheduled: the endpoint returned an empty completion with "
                f"done_reason={finish_reason} and no tokens"
                + (f" (model={label})" if label else "")
            )
        if attempt <= retries:
            logger.warning(
                "empty_model_response model=%s attempt=%d/%d finish_reason=%s; retrying",
                label or "unknown",
                attempt,
                retries + 1,
                finish_reason or "unknown",
            )
    raise LLMEmptyResponseError(
        f"model returned an empty response after {attempts} attempt(s)"
        + (f" (model={label})" if label else "")
    )


def _fallback_allowed(explicit: bool | None) -> bool:
    if explicit is not None:
        return explicit
    return os.environ.get(LLM_ALLOW_CLOUD_FALLBACK_ENV, "").strip().casefold() in _TRUE_VALUES


def _retryable_local_error(exc: Exception) -> bool:
    if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
        return True
    name = type(exc).__name__.casefold()
    if any(token in name for token in ("connect", "timeout", "network", "transport")):
        return True
    status = getattr(exc, "status_code", None)
    try:
        if status is not None and int(status) >= 500:
            return True
    except (TypeError, ValueError):
        pass
    return False


class OllamaProvider:
    """Local-first Ollama backend implementing LLMProvider."""

    def __init__(self, host: str | None = None, min_vram_gb: float | None = None):
        self._host_override = publish_llm_host(host) or None
        self._min_vram_gb = min_vram_gb

    def chat(self, request: ChatRequest) -> LLMResponse:
        mode, resolved = resolve_endpoint(request.model)
        use_model = resolved
        actual_mode = mode
        fallback_used = False
        fallback_reason = ""
        opts = merge_options(request.options)
        kwargs: dict[str, Any] = {"format": request.schema} if request.schema is not None else {}
        keep_alive = os.environ.get("OLLAMA_KEEP_ALIVE", "").strip()
        if keep_alive:
            kwargs["keep_alive"] = keep_alive
        messages = [
            {"role": "system", "content": request.system},
            {"role": "user", "content": request.user},
        ]
        if os.environ.get("OLLAMA_THINK", "").strip().casefold() not in _TRUE_VALUES:
            kwargs["think"] = False
        host = resolve_llm_host(self._host_override)
        client = _client(host)

        def send(model_name: str):
            return client.chat(model=model_name, messages=messages, options=opts, **kwargs)

        def send_with_fallback():
            """One provider exchange, applying the authorised fallbacks.

            Two fallbacks exist and they are not the same thing:

            * **local -> smaller local** (``LACLAUGPT_LLM_FALLBACK_MODELS``) keeps the work on this host. It
              exists because a 12B model that times out or cannot fit in VRAM makes a slot worthless, while a
              smaller local model still produces a usable analysis on the same machine (#302).
            * **local -> cloud** is the older, separately authorised path; the AI26 wrapper sets
              ``LACLAUGPT_CLOUD_ALLOWED=false``, so in production it is off.
            """
            nonlocal use_model, actual_mode, fallback_used, fallback_reason
            try:
                return send(use_model)
            except Exception as exc:
                local_soft_failure = (
                    mode == "local" and not _looks_cloud(use_model) and _retryable_local_error(exc)
                )
                cloud_allowed = local_soft_failure and _fallback_allowed(
                    request.allow_cloud_fallback
                )
                if not local_soft_failure:
                    status = getattr(exc, "status_code", None)
                    if isinstance(status, int) and 500 <= status <= 599:
                        raise TransientProviderError(f"Ollama call failed: {exc}") from exc
                    raise ProviderError(f"Ollama call failed: {exc}") from exc

                original_error = f"{type(exc).__name__}: {exc}"
                for smaller in _local_fallback_models(use_model):
                    # Local-only by construction: a configured fallback that names a cloud model is refused,
                    # because silently moving restricted corpus text to a provider is never a degraded mode.
                    # This path also does not consult the cloud authorisation switch - staying on the host
                    # needs no permission to leave it.
                    if _looks_cloud(smaller):
                        logger.warning(
                            "ignoring cloud model %s in LACLAUGPT_LLM_FALLBACK_MODELS on a local route",
                            smaller,
                        )
                        continue
                    try:
                        logger.warning(
                            "local Ollama %s failed (%s); retrying with smaller local model %s",
                            use_model,
                            exc,
                            smaller,
                        )
                        response = send(smaller)
                        use_model = smaller
                        actual_mode = "local"
                        fallback_used = True
                        fallback_reason = f"{original_error} (smaller local model {smaller})"
                        return response
                    except Exception as smaller_exc:  # noqa: BLE001 - try the next candidate
                        exc = smaller_exc
                        continue

                if not cloud_allowed:
                    status = getattr(exc, "status_code", None)
                    if isinstance(status, int) and 500 <= status <= 599:
                        raise TransientProviderError(f"Ollama call failed: {exc}") from exc
                    raise ProviderError(f"Ollama call failed: {exc}") from exc

                cloud_model = os.environ.get(LLM_CLOUD_ENV) or LLM_DEFAULT_CLOUD
                logger.warning(
                    "local Ollama failed with retryable error (%s); authorised fallback to %s",
                    exc,
                    cloud_model,
                )
                response = send(cloud_model)
                use_model = cloud_model
                actual_mode = "cloud"
                fallback_used = True
                fallback_reason = f"{type(exc).__name__}: {exc}"
                return response

        # A 200 with no content is not an answer: retry a bounded number of times, then
        # fail loudly instead of returning an empty analysis (issue #372).
        completion = complete_with_empty_retry(send_with_fallback, label=use_model)
        content = completion.content
        finish_reason = completion.finish_reason
        truncated = completion.truncated
        provenance = LLMCallProvenance(
            requested_mode=mode,
            requested_model=request.model,
            resolved_model=resolved,
            actual_mode=actual_mode,
            actual_model=use_model,
            actual_model_digest=model_digest(use_model),
            endpoint=host or "default endpoint",
            fallback_used=fallback_used,
            fallback_reason=fallback_reason,
            attempts=completion.attempts,
        )
        logger.debug(
            "LLM response requested=%s/%s actual=%s/%s fallback=%s attempts=%d",
            mode,
            resolved,
            actual_mode,
            use_model,
            fallback_used,
            completion.attempts,
        )
        return LLMResponse(
            content=content,
            provenance=provenance,
            finish_reason=finish_reason,
            truncated=truncated,
        )
