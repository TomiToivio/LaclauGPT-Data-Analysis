"""One sanitized record per failed task: what failed, where, and how much came back.

Owner decision (#359, 2026-12-15): a failed model call must record the **error class, a
reason code, the finish reason, the response length, the token budget and the stage** — and
must not carry arbitrary exception messages, prompt text or model output into a durable
record or a log line.

Why the distinction matters. A provider exception's message is free text assembled by a
library; for a chat completion it can quote the request (which is our prompt), the upstream
body (which can echo source text) or a URL with a key in a query string. Recording it because
it is convenient turns the failure collection into a copy of the corpus. A *count* of the
response and a *named* reason answer the operational question — did the model stop early, did
the provider return nothing, was the schema wrong — without that copy.

Exception classes we own are safe to quote: their messages are written here, describe a
condition rather than a payload, and are still truncated and whitespace-collapsed so a long
one cannot smuggle content.
"""

from __future__ import annotations

import json

#: Exception class name -> reason code. First match walking the MRO wins, so a subclass
#: inherits its parent's reason unless it names a more specific one.
REASON_BY_CLASS: dict[str, str] = {
    "LLMTruncationError": "truncated_output",
    "LLMEmptyResponseError": "empty_response",
    "LLMNotScheduledError": "model_not_scheduled",
    "TransientProviderError": "provider_unavailable",
    "ProviderError": "provider_error",
    "JSONDecodeError": "invalid_json",
    "ValueError": "contract_violation",
    "ValidationError": "schema_validation",
    "TimeoutError": "timeout",
    "ConnectionError": "connection_error",
    "ObjectStoreError": "object_store_unavailable",
    "QuotaExceeded": "object_store_quota",
}

#: Classes whose message is ours, not a provider's: safe in bounded form.
#: Only the three classes whose text this module's own callers write. ``ProviderError`` and
#: ``TransientProviderError`` are excluded on purpose: adapters raise them with whatever the
#: upstream said, so their message can carry the request or the response body.
QUOTABLE_CLASSES = frozenset(
    {
        "LLMTruncationError",
        "LLMEmptyResponseError",
        "LLMNotScheduledError",
        # Raised by this pipeline's own contract validators ("task/run manifest mismatch:
        # codebook_revision"), where the message *is* the diagnosis. Still bounded to 160 chars.
        "ValueError",
    }
)

_MAX_QUOTED_CHARS = 160


def _class_names(exc: BaseException) -> list[str]:
    return [cls.__name__ for cls in type(exc).__mro__]


def reason_code(exc: BaseException) -> str:
    """The closest named reason for this exception, or ``unclassified``."""
    for name in _class_names(exc):
        if name in REASON_BY_CLASS:
            return REASON_BY_CLASS[name]
    return "unclassified"


def _quoted_message(exc: BaseException) -> str:
    """A short message only for the exception classes this project writes itself."""
    if not any(name in QUOTABLE_CLASSES for name in _class_names(exc)):
        return ""
    text = " ".join(str(exc).split())
    return text[:_MAX_QUOTED_CHARS]


def _response_chars(exc: BaseException) -> int | None:
    """Length of the model output attached to the failure, never the output itself."""
    raw = getattr(exc, "response_raw", None)
    if isinstance(raw, str):
        return len(raw)
    if isinstance(raw, bytes):
        return len(raw)
    return None


def describe_failure(
    exc: BaseException,
    *,
    stage: str = "",
    max_tokens: int | None = None,
) -> dict[str, object]:
    """Structured, content-free description of one failure.

    ``stage`` is the task type (for example ``ai26_phase2``); ``max_tokens`` is the output
    budget the call was given, which is what distinguishes "the model rambled" from "the
    budget was too small for this document".
    """
    record: dict[str, object] = {
        "error_class": type(exc).__name__,
        "reason_code": reason_code(exc),
        "stage": stage,
        "finish_reason": str(getattr(exc, "finish_reason", "") or "")[:40],
        "timed_out": isinstance(exc, TimeoutError),
    }
    chars = _response_chars(exc)
    if chars is not None:
        record["response_chars"] = chars
    if max_tokens is not None:
        record["max_tokens"] = int(max_tokens)
    decode = getattr(exc, "decode_diagnostics", None)
    if isinstance(decode, dict):
        # Shape labels and counts only: the classifier already guarantees no fragments.
        for key in (
            "decode_shape",
            "decode_position",
            "decode_response_chars",
            "decode_brace_balance",
            "decode_bracket_balance",
        ):
            if key in decode:
                record[key] = decode[key]
    quoted = _quoted_message(exc)
    if quoted:
        record["message"] = quoted
    return record


def format_failure(record: dict[str, object]) -> str:
    """Render a description as one log-safe line of ``key=value`` pairs."""
    parts: list[str] = []
    for key in (
        "error_class",
        "reason_code",
        "stage",
        "finish_reason",
        "response_chars",
        "max_tokens",
        "decode_shape",
        "decode_response_chars",
        "decode_brace_balance",
        "decode_bracket_balance",
        "message",
    ):
        value = record.get(key)
        if value in (None, "", 0) and key != "response_chars":
            continue
        if isinstance(value, str):
            parts.append(f"{key}={json.dumps(value)}")
        else:
            parts.append(f"{key}={value}")
    return " ".join(parts) or f"error_class={record.get('error_class', 'Exception')}"
