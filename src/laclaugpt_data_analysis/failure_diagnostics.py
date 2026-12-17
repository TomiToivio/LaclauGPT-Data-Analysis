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

Exception messages are never trusted by class alone. Preserve only a fixed diagnosis
for the known manifest mismatch contract; only allowlisted field names are retained.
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


def _class_names(exc: BaseException) -> list[str]:
    return [cls.__name__ for cls in type(exc).__mro__]


def reason_code(exc: BaseException) -> str:
    """The closest named reason for this exception, or ``unclassified``."""
    for name in _class_names(exc):
        if name in REASON_BY_CLASS:
            return REASON_BY_CLASS[name]
    return "unclassified"


def _quoted_message(exc: BaseException) -> str:
    """Preserve a fixed contract diagnosis, never arbitrary exception text."""
    prefix = "task/run manifest mismatch: "
    if type(exc) is ValueError and str(exc).startswith(prefix):
        # These labels are the static keys in validate_task, never manifest values.
        fields = ("project_id", "run_id", "schema_version", "config_revision", "codebook_revision")
        reported = str(exc).removeprefix(prefix).split(", ")
        if reported and all(name in fields for name in reported):
            return prefix + ", ".join(name for name in fields if name in reported)
        return "task/run manifest mismatch"
    return ""


def safe_finish_reason(value: object) -> str:
    """Return a known protocol label, never provider-supplied free text."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        label = value.casefold()
        if label in {
            "stop",
            "length",
            "max_tokens",
            "max_token",
            "token_limit",
            "tool_calls",
            "function_call",
            "content_filter",
            "end_turn",
            "eos",
        }:
            return label
    return "unknown"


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
        "finish_reason": safe_finish_reason(getattr(exc, "finish_reason", None)),
        "timed_out": isinstance(exc, TimeoutError),
    }
    chars = _response_chars(exc)
    if chars is not None:
        record["response_chars"] = chars
    if max_tokens is None:
        max_tokens = getattr(exc, "max_tokens", None)
    if max_tokens is None:
        max_tokens = getattr(exc, "output_budget_tokens", None)
    if isinstance(max_tokens, int) and not isinstance(max_tokens, bool) and max_tokens > 0:
        record["max_tokens"] = max_tokens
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
        if value is None or value == "" or (value == 0 and key != "response_chars"):
            continue
        if isinstance(value, str):
            parts.append(f"{key}={json.dumps(value)}")
        else:
            parts.append(f"{key}={value}")
    return " ".join(parts) or f"error_class={record.get('error_class', 'Exception')}"
