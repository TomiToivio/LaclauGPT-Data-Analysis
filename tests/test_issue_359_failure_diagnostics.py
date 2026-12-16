"""Sanitized failure records (#359, owner decision 2026-12-15).

The rule being pinned: a failed task records **what kind of failure it was, where, and how
much came back** — never the provider's message, the prompt, or the model's output.

The bounded `response_raw` capture (16 KiB, #283) is a separate, deliberate design and is not
touched here; these tests only assert that the *shape* survives when there is no body at all,
and that the error string written to the queue / dead letter carries no free text.
"""

from __future__ import annotations

import json

import pytest
from pydantic import BaseModel, ValidationError

from laclaugpt_data_analysis.failure_diagnostics import (
    describe_failure,
    format_failure,
    reason_code,
)
from laclaugpt_data_analysis.llm.base import (
    LLMEmptyResponseError,
    LLMNotScheduledError,
    LLMTruncationError,
    ProviderError,
    TransientProviderError,
)
from laclaugpt_data_analysis.task_queue.models import bounded_failure_diagnostics


def _provider_error(message: str) -> ProviderError:
    return ProviderError(message)


def test_a_provider_message_is_never_copied() -> None:
    """The class, not the text: a 502 body can echo the prompt or the upstream document."""
    exc = _provider_error(
        "502 Bad Gateway for model qwen3.8-flash; request body: "
        '{"messages": [{"role": "user", "content": "PRIVATE SOURCE TEXT"}]}'
    )
    record = describe_failure(exc, stage="ai26_phase2", max_tokens=4096)
    assert record["error_class"] == "ProviderError"
    assert record["reason_code"] == "provider_error"
    assert record["stage"] == "ai26_phase2"
    assert record["max_tokens"] == 4096
    assert "message" not in record
    assert "PRIVATE SOURCE TEXT" not in format_failure(record)


def test_reason_codes_follow_the_class_hierarchy() -> None:
    assert reason_code(TransientProviderError("x")) == "provider_unavailable"
    assert reason_code(LLMNotScheduledError("x")) == "model_not_scheduled"
    assert reason_code(LLMEmptyResponseError("x")) == "empty_response"
    assert reason_code(LLMTruncationError("x")) == "truncated_output"
    assert reason_code(ValueError("x")) == "contract_violation"
    assert reason_code(RuntimeError("x")) == "unclassified"


def test_finish_reason_and_response_length_are_counts_not_content() -> None:
    exc = LLMTruncationError("output stopped at the ceiling")
    # The LLM boundary attaches these to the exception; dynamic attributes are how it does it.
    exc.finish_reason = "length"  # type: ignore[attr-defined]
    exc.response_raw = "a" * 900  # type: ignore[attr-defined]  # output, never recorded as text
    record = describe_failure(exc, stage="ai26_phase2", max_tokens=8192)
    assert record["finish_reason"] == "length"
    assert record["response_chars"] == 900
    line = format_failure(record)
    assert "response_chars=900" in line
    assert "aaaaaaaa" not in line
    assert "message" not in record
    assert "truncated_output" in line


def test_json_shape_labels_survive_without_fragments() -> None:
    exc = json.JSONDecodeError("Unterminated string starting at", '{"label": "a privat', 19)
    exc.response_raw = '{"label": "a private sentence'  # type: ignore[attr-defined]
    exc.finish_reason = "length"  # type: ignore[attr-defined]
    exc.decode_diagnostics = {  # type: ignore[attr-defined]
        "decode_shape": "possibly_truncated",
        "decode_position": 19,
        "decode_response_chars": 30,
        "decode_brace_balance": 1,
        "decode_bracket_balance": 0,
    }
    record = describe_failure(exc)
    assert record["reason_code"] == "invalid_json"
    assert record["decode_shape"] == "possibly_truncated"
    assert "private sentence" not in format_failure(record)


def test_the_shape_survives_when_the_provider_returned_no_body() -> None:
    """This is the gap the durable store had: no body meant no diagnostics at all."""
    kept = bounded_failure_diagnostics(
        {
            "error_class": "TransientProviderError",
            "reason_code": "provider_unavailable",
            "stage": "ai26_phase2",
            "max_tokens": 2048,
        }
    )
    assert kept["reason_code"] == "provider_unavailable"
    assert kept["stage"] == "ai26_phase2"
    assert kept["max_tokens"] == 2048
    assert "response_raw" not in kept


def test_the_shape_is_carried_alongside_a_bounded_body() -> None:
    kept = bounded_failure_diagnostics(
        {
            "response_raw": "x" * 100,
            "finish_reason": "length",
            "error_class": "LLMTruncationError",
            "reason_code": "truncated_output",
            "stage": "ai26_phase2",
            "output_budget_tokens": 8192,
            "generated_output_chars": 100,
            "diagnostic_only": True,
        }
    )
    assert kept["reason_code"] == "truncated_output"
    assert kept["output_budget_tokens"] == 8192
    assert kept["response_raw"] == "x" * 100  # unchanged: the #283 capture is deliberate
    assert kept["finish_reason"] == "length"


@pytest.mark.parametrize("value", [None, {}, {"infrastructure": True}])
def test_empty_diagnostics_do_not_grow_a_spurious_shape(value) -> None:
    kept = bounded_failure_diagnostics(value)
    assert "reason_code" not in kept
    assert kept.get("infrastructure") is True if value and value.get("infrastructure") else True


def test_validation_error_input_never_leaks() -> None:
    class Payload(BaseModel):
        number: int

    with pytest.raises(ValidationError) as caught:
        Payload.model_validate({"number": "PRIVATE SOURCE TEXT"})
    record = describe_failure(caught.value)
    assert record["reason_code"] == "schema_validation"
    assert "message" not in record
    assert "PRIVATE SOURCE TEXT" not in format_failure(record)


def test_value_error_message_is_not_trusted() -> None:
    for exc in (
        ValueError("PRIVATE SOURCE TEXT"),
        ValueError("task/run manifest mismatch: PRIVATE SOURCE TEXT"),
        LLMTruncationError("PRIVATE SOURCE TEXT"),
    ):
        assert "PRIVATE SOURCE TEXT" not in format_failure(describe_failure(exc))


def test_manifest_mismatch_keeps_only_known_field_names() -> None:
    record = describe_failure(
        ValueError("task/run manifest mismatch: config_revision, codebook_revision")
    )
    assert record["message"] == "task/run manifest mismatch: config_revision, codebook_revision"
    mixed = describe_failure(
        ValueError("task/run manifest mismatch: codebook_revision, PRIVATE SOURCE TEXT")
    )
    assert mixed["message"] == "task/run manifest mismatch"
    assert "PRIVATE SOURCE TEXT" not in format_failure(mixed)


def test_no_response_count_is_not_rendered_as_none() -> None:
    assert "response_chars" not in format_failure(describe_failure(ValueError("example")))


def test_unknown_finish_reason_is_not_persisted() -> None:
    exc = ProviderError("PRIVATE SOURCE TEXT")
    exc.finish_reason = "PRIVATE SOURCE TEXT"  # type: ignore[attr-defined]
    exc.max_tokens = 2048  # type: ignore[attr-defined]
    record = describe_failure(exc)
    assert record["finish_reason"] == "unknown"
    assert record["max_tokens"] == 2048
    assert "PRIVATE SOURCE TEXT" not in format_failure(record)
    kept = bounded_failure_diagnostics({"finish_reason": exc.finish_reason})
    assert kept["finish_reason"] == "unknown"


def test_terminal_output_budget_is_retained_when_available() -> None:
    exc = LLMTruncationError("example")
    exc.output_budget_tokens = 8192  # type: ignore[attr-defined]
    assert describe_failure(exc)["max_tokens"] == 8192
    assert "max_tokens" not in describe_failure(ValueError("example"))
