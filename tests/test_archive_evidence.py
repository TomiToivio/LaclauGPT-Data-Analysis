"""Synthetic adaptation of the CC0 current-record evidence tests at 5978efc."""

from copy import deepcopy

import pytest

from laclaugpt_data_analysis.ep24_compat.evidence import evidence_windows
from laclaugpt_data_analysis.ep24_compat.roundtrip import to_core, to_legacy
from laclaugpt_data_analysis.prompt_budget import BudgetError


def test_windows_leave_the_historical_payload_intact():
    record = {
        "asr_transcript": "  Ääni",
        "ocr_1": "Näkyvä teksti " * 100,
        "summary_analysis": "model interpretation",
        "rag_context_json": "other recording",
        "dna_statements_json": ["unrelated inference"],
        "vllm_video_raw_output": "raw response",
    }
    original = deepcopy(record)
    envelope = to_core(record, source_id="fixture")
    windows = evidence_windows(envelope["legacy"], cap_tokens=9)
    assert list(windows) == ["asr_transcript", "ocr_1", "summary_analysis"]
    assert sum(w.selected_tokens for w in windows.values()) <= 9
    assert windows["asr_transcript"].coverage == "full"
    assert windows["ocr_1"].truncated
    assert windows["summary_analysis"].reason == "context_exhausted"
    for name, window in windows.items():
        assert window.text == original[name][window.start_char : window.end_char]
    assert to_legacy(envelope) == original


def test_missing_values_do_not_become_evidence():
    record = {
        "asr_transcript": " NaN ",
        "ocr_1": {"unexpected": True},
        "summary_analysis": "inferred",
    }
    windows = evidence_windows(record, cap_tokens=100)
    assert windows["asr_transcript"].reason == windows["ocr_1"].reason == "no_text"
    assert windows["summary_analysis"].text == "inferred"
    with pytest.raises(BudgetError):
        evidence_windows({}, cap_tokens=-1)
