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
    record = CanonicalRecord(
        source_url="https://example.invalid/1",
        content={
            "text": "A synthetic text",
            "media_references": [{"kind": "video", "ref": "remote"}],
            "frames": [{"id": "f1", "timestamp_seconds": 1, "media_ref": "remote"}],
        },
    )
    provider = SequencedProvider([MultimodalSummaryProposal(summary="Text"), DiscourseProposal()])

    def forbidden(_):
        raise AssertionError("must not preprocess media")

    result = run_canonical_pipeline(
        record, provider=provider, preprocessor=forbidden, project_profile="ai26", model="fake"
    )
    assert len(provider.requests) == 2
    assert not provider.requests[0].images
    assert result.intermediate.stage_outputs["frame_analysis_skipped"][-1]["status"] == "disabled"
    assert result.intermediate.stage_outputs["video_analysis_skipped"][-1]["status"] == "disabled"


def test_temporal_video_uses_ordered_samples_and_is_idempotent(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.mp4"
    path.touch()
    record = CanonicalRecord(
        source_url="https://example.invalid/2",
        content={
            "media_references": [{"kind": "video", "ref": "video-1", "local_ref": str(path)}],
        },
    )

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
    assert (
        CanonicalRecord.model_validate_json(record.model_dump_json()).source_url
        == record.source_url
    )


def test_opt_in_missing_frame_does_not_invent_visual_evidence():
    record = CanonicalRecord(
        source_url="https://example.invalid/missing",
        content={
            "text": "Synthetic text",
            "frames": [
                {
                    "id": "missing",
                    "timestamp_seconds": 0,
                    "media_ref": "https://example.invalid/frame.jpg",
                }
            ],
        },
    )
    record.intermediate.frame_analysis.append({"frame_id": "old", "analysis": {"old": True}})
    provider = SequencedProvider([MultimodalSummaryProposal(summary="Text"), DiscourseProposal()])
    result = run_canonical_pipeline(
        record,
        provider=provider,
        project_profile="ai26",
        model="fake",
        context=PipelineContext(project_config={"media_analysis_enabled": True}),
    )
    assert len(provider.requests) == 2
    assert not result.intermediate.frame_analysis
    assert (
        result.intermediate.stage_outputs["frame_analysis_skipped"][-1]["status"] == "missing_media"
    )


def test_video_failure_replaces_previous_success(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.mp4"
    path.touch()
    record = CanonicalRecord(
        source_url="https://example.invalid/retry",
        content={
            "media_references": [{"kind": "video", "ref": "video-1", "local_ref": str(path)}],
        },
    )
    record.intermediate.stage_outputs["video_analysis"] = [{"status": "processed"}]

    def failed(*args):
        raise ValueError("synthetic decode failure")

    monkeypatch.setattr("laclaugpt_data_analysis.stages.video.sample_video", failed)
    provider = SequencedProvider([])
    analyze_video(record, provider=provider, context=PipelineContext(), model="fake")
    assert not provider.requests
    assert record.intermediate.stage_outputs["video_analysis"] == [
        {"status": "failed", "media_ref": "video-1", "error_type": "ValueError"},
    ]


def test_contextual_ai26_default_does_not_touch_media():
    from laclaugpt_data_analysis.contextual_pipeline import run_contextual_canonical_pipeline

    record = CanonicalRecord(
        source_url="https://example.invalid/contextual",
        content={
            "text": "Synthetic source text",
            "frames": [{"id": "missing", "timestamp_seconds": 0, "media_ref": "remote"}],
        },
    )
    provider = SequencedProvider([MultimodalSummaryProposal(summary="Text"), DiscourseProposal()])

    def forbidden(_):
        raise AssertionError("media preprocessing must stay disabled")

    result = run_contextual_canonical_pipeline(
        record,
        provider=provider,
        project_id="ai26",
        project_profile="ai26",
        preprocessor=forbidden,
        model="fake",
    )
    assert len(provider.requests) == 2
    assert not any(request.images for request in provider.requests)
    assert result.intermediate.stage_outputs["video_analysis_skipped"][-1]["status"] == "disabled"


def test_actual_silent_video_sampling(tmp_path):
    import shutil
    import subprocess

    import pytest

    from laclaugpt_data_analysis.stages.video import sample_video

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("optional media tools not installed")
    video = tmp_path / "synthetic.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=64x64:r=12:d=2",
            "-an",
            "-c:v",
            "mpeg4",
            str(video),
        ],
        check=True,
        timeout=30,
    )
    samples = sample_video(video, tmp_path)
    timestamps = [timestamp for timestamp, _ in samples]
    assert len(samples) == 6
    assert timestamps == sorted(set(timestamps))
    assert timestamps[0] == 0
    assert all(Path(path).stat().st_size > 0 for _, path in samples)


def test_video_invalid_structured_output_is_not_stored(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.mp4"
    path.touch()
    record = CanonicalRecord(
        source_url="https://example.invalid/invalid",
        content={
            "media_references": [{"kind": "video", "ref": "video-1", "local_ref": str(path)}],
        },
    )
    monkeypatch.setattr(
        "laclaugpt_data_analysis.stages.video.sample_video",
        lambda path, directory: [(0.0, str(path))],
    )
    invalid = {"temporal_observations": [" "], "limitations": []}
    provider = SequencedProvider([invalid, invalid])
    analyze_video(record, provider=provider, context=PipelineContext(), model="fake")
    assert len(provider.requests) == 2
    output = record.intermediate.stage_outputs["video_analysis"][-1]
    assert output["status"] == "failed"
    assert "proposal" not in output
