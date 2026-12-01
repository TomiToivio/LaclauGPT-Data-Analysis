"""Synthetic review runs check the evidence and instructions sent to each model."""

import pytest

from analysis.phase_1.social_semiotics import Phase1Store, SourceItem, run_phase_1
from analysis.phase_1.social_semiotics import review_prompts as prompts


@pytest.mark.parametrize(
    ("text", "image", "video"),
    [
        ("We support a higher minimum wage.", "", ""),
        ("We support tax cuts.", "", ""),
        ("We reject populism.", "", ""),
        ("We the people demand change.", "", ""),
        ("", "still.jpg", ""),
        ("", "", "silent.mp4"),
        ("The gates are open.", "closed-gates.jpg", ""),
    ],
)
def test_candidate_evidence(tmp_path, text, image, video):
    item = SourceItem(
        source_id="sample",
        project_id="synthetic",
        text=text,
        image_path=image,
        video_path=video,
    )
    store = Phase1Store(tmp_path / "candidate.sqlite")
    calls = []

    def model(prompt, evidence):
        calls.append((prompt, evidence))
        if evidence == image and image:
            return "A closed gate. The group label is illegible."
        if evidence == video and video:
            return "A person enters. Audio unavailable."
        return "The available evidence limits the interpretation. " * 3

    analyze = prompts.for_review(model)
    result = run_phase_1(item, store, analyze=analyze)
    assert result.analysis and not result.failed
    expected = ([prompts.IMAGE] if image else []) + ([prompts.VIDEO] if video else [])
    assert [prompt for prompt, _ in calls] == [
        f"{prompts.COMMON}\n\n{part}" for part in [*expected, prompts.SYNTHESIS]
    ]
    evidence = calls[-1][1]
    assert text in evidence
    if image:
        assert "IMAGE DESCRIPTION:\nA closed gate." in evidence
    if video:
        assert "VIDEO DESCRIPTION:\nA person enters. Audio unavailable." in evidence
    count = len(calls)
    assert run_phase_1(item, store, analyze=analyze).analysis == result.analysis
    assert len(calls) == count
