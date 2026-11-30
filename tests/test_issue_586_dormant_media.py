from pathlib import Path

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.canonical_pipeline import (
    DiscourseProposal,
    PipelineContext,
    run_canonical_pipeline,
)
from laclaugpt_data_analysis.social_semiotic import MultimodalSummaryProposal
from laclaugpt_data_analysis.stages.video import analyze_video
from test_ai26_multimodal_preanalysis import SequencedProvider


def test_media_bearing_ai26_default_never_preprocesses_or_sends_pixels():
    record = CanonicalRecord(source_url="https://example.invalid/1", content={
        "text": "A synthetic text", "media_references": [{"kind": "video", "ref": "remote"}],
        "frames": [{"id": "f1", "timestamp_seconds": 1, "media_ref": "remote"}],
    })
    provider = SequencedProvider([MultimodalSummaryProposal(summary="Text"), DiscourseProposal()])

    def forbidden(_):
        raise AssertionError("must not preprocess media")

    result = run_canonical_pipeline(record, provider=provider, preprocessor=forbidden,
                                    project_profile="ai26", model="fake")
    assert len(provider.requests) == 2
    assert not provider.requests[0].images
    assert result.intermediate.stage_outputs["frame_analysis_skipped"][-1]["status"] == "disabled"
    assert result.intermediate.stage_outputs["video_analysis_skipped"][-1]["status"] == "disabled"


def test_temporal_video_uses_ordered_samples_and_is_idempotent(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.mp4"
    path.touch()
    record = CanonicalRecord(source_url="https://example.invalid/2", content={
        "media_references": [{"kind": "video", "ref": "video-1", "local_ref": str(path)}],
    })

    def samples(_path, directory):
        return [(0.0, str(Path(directory) / "a.jpg")), (2.0, str(Path(directory) / "b.jpg"))]

    monkeypatch.setattr("laclaugpt_data_analysis.stages.video.sample_video", samples)
    payload = {"temporal_observations": ["Scene changes"], "limitations": ["No audio"]}
    provider = SequencedProvider([payload, payload])
    for _ in range(2):
        analyze_video(record, provider=provider, context=PipelineContext(), model="fake")
    assert len(provider.requests[0].images) == 2
    outputs = record.intermediate.stage_outputs["video_analysis"]
    assert len(outputs) == 1
    assert outputs[0]["timestamps_seconds"] == [0.0, 2.0]
    assert outputs[0]["coverage"] == "sampled_visual_only_no_audio"
    assert CanonicalRecord.model_validate_json(record.model_dump_json()).source_url == record.source_url
