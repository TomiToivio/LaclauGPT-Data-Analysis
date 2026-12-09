"""Provider selection for strategies, reusing the analysis package's LLM contract.

Two adapters cover the three supported deployments:

* ``ollama_local`` and ``ollama_cloud`` use the existing :class:`OllamaProvider`, which already
  records the endpoint, the model that actually answered and whether an authorised fallback was used.
* ``qwen_cloud`` speaks the OpenAI-compatible DashScope endpoint the AI26 analysis runs on
  (``LACLAUGPT_QWENCLOUD_BASE_URL`` / ``LACLAUGPT_QWENCLOUD_API_KEY``, falling back to
  ``DASHSCOPE_*``). It is a separate adapter because the repository has no OpenAI-compatible
  ``LLMProvider`` yet, and a strategy must not pretend a hosted endpoint is a local one.

Nothing here reads a credential from a settings file, logs one, or falls back to a cloud provider
unless the settings say so explicitly. Model names are configuration; the adapters are not.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from ..llm.base import (
    ChatRequest,
    LLMCallProvenance,
    LLMProvider,
    LLMResponse,
    ProviderError,
    TransientProviderError,
)
from .settings import ProviderSettings, StrategySettingsError

DEFAULT_QWEN_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"


class QwenCloudProvider:
    """OpenAI-compatible chat adapter for Qwen Cloud (DashScope), returning the shared contract."""

    def __init__(
        self,
        *,
        model: str,
        base_url: str = "",
        api_key: str = "",
        timeout_seconds: int = 300,
        enable_thinking: bool = False,
    ) -> None:
        if not model.strip():
            raise StrategySettingsError("qwen_cloud requires an explicit provider.model")
        self.model = model
        self.base_url = (
            base_url
            or os.getenv("LACLAUGPT_QWENCLOUD_BASE_URL")
            or os.getenv("DASHSCOPE_BASE_URL")
            or DEFAULT_QWEN_BASE_URL
        ).rstrip("/")
        self.api_key = (
            api_key
            or os.getenv("LACLAUGPT_QWENCLOUD_API_KEY")
            or os.getenv("DASHSCOPE_API_KEY")
            or ""
        )
        self.timeout_seconds = timeout_seconds
        # Qwen3 hybrid models spend completion budget on hidden reasoning, which truncates a
        # structured answer (documented in AGENTS.md). Off unless the operator opts in.
        self.enable_thinking = enable_thinking

    def chat(self, request: ChatRequest) -> LLMResponse:
        if not self.api_key:
            raise StrategySettingsError(
                "No Qwen Cloud API key: set LACLAUGPT_QWENCLOUD_API_KEY or DASHSCOPE_API_KEY"
            )
        payload: dict[str, Any] = {
            "model": request.model or self.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
            "temperature": float(request.options.get("temperature", 0.0)),
            "max_tokens": int(request.options.get("num_predict", 4096)),
        }
        if request.schema is not None:
            payload["response_format"] = {"type": "json_object"}
        if not self.enable_thinking:
            payload["enable_thinking"] = False
        http_request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(  # noqa: S310 - configured endpoint, no redirects followed
                http_request, timeout=self.timeout_seconds
            ) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            retryable = exc.code >= 500 or exc.code == 429
            message = f"Qwen Cloud refused the request (HTTP {exc.code})"
            raise (TransientProviderError if retryable else ProviderError)(message) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise TransientProviderError(
                f"Qwen Cloud endpoint unreachable ({type(exc).__name__})"
            ) from exc
        except json.JSONDecodeError as exc:
            raise ProviderError("Qwen Cloud returned a body that is not JSON") from exc

        choices = body.get("choices") or []
        choice = choices[0] if choices else {}
        message = choice.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("Qwen Cloud returned an empty completion")
        finish_reason = str(choice.get("finish_reason") or "")
        return LLMResponse(
            content=content,
            provenance=LLMCallProvenance(
                requested_mode="qwen_cloud",
                requested_model=request.model or self.model,
                resolved_model=self.model,
                actual_mode="qwen_cloud",
                actual_model=str(body.get("model") or self.model),
                endpoint=self.base_url,
                fallback_used=False,
            ),
            finish_reason=finish_reason,
            truncated=finish_reason == "length",
        )


def build_provider(settings: ProviderSettings) -> LLMProvider:
    """Return the provider the settings name, or refuse rather than guess."""
    settings.validate()
    if settings.kind in {"ollama_local", "ollama_cloud"}:
        from ..llm.ollama import OllamaProvider

        return OllamaProvider(host=settings.endpoint or None)
    if settings.kind == "qwen_cloud":
        return QwenCloudProvider(
            model=settings.model,
            base_url=settings.endpoint,
            timeout_seconds=settings.timeout_seconds,
        )
    raise StrategySettingsError(f"unsupported provider kind {settings.kind!r}")
