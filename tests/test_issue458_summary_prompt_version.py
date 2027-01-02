"""#458: AI26 summary receives a versioned verbatim-text instruction without changing EP24."""

import pytest

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.prompt_library import load_prompt
from laclaugpt_data_analysis.stages import summary
from laclaugpt_data_analysis.stages.shared import PipelineContext


def test_ai26_summary_v3_is_versioned_and_preserves_legacy_prompt():
    original = load_prompt("multimodal.summary_analysis", version="v2")
    updated = load_prompt("multimodal.summary_analysis", version="v3")
    assert original.sha256 != updated.sha256
    assert "contiguous verbatim source span" in updated.text
    assert "contiguous verbatim source span" not in original.text


@pytest.mark.parametrize(("profile", "expected"), [("ai26", "v3"), ("AI26", "v3"), ("other", "v2")])
def test_summary_stage_only_selects_v3_for_ai26(monkeypatch, profile, expected):
    calls = []

    def capture_prompt(prompt_id, *, version):
        calls.append((prompt_id, version))
        return load_prompt(prompt_id, version=version)

    class StopBeforeModel(Exception):
        pass

    def stop_before_model(*args, **kwargs):
        raise StopBeforeModel

    monkeypatch.setattr(summary, "load_prompt", capture_prompt)
    monkeypatch.setattr(summary, "chat_structured", stop_before_model)
    record = CanonicalRecord(
        source_url="https://example.invalid/item",
        content={"text": "AI should serve democratic society."},
    )
    with pytest.raises(StopBeforeModel):
        summary.summarize_record(
            record,
            provider=None,
            context=PipelineContext(),
            codebook_entries=[],
            model="fake",
            prompt_version="test",
            project_profile=profile,
            allow_cloud_fallback=False,
        )

    assert ("multimodal.summary_analysis", expected) in calls
