"""Preserve strict opt-in while simplifying the media routing condition."""

import pytest

from laclaugpt_data_analysis.stages.shared import PipelineContext
from laclaugpt_data_analysis.stages.video import media_enabled


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        ({}, False),
        ({"media_analysis_enabled": "true"}, False),
        ({"media_analysis_enabled": 1}, False),
        ({"media_analysis_enabled": False, "video_analysis_enabled": True}, False),
        ({"media_analysis_enabled": True}, True),
        (
            {
                "media_analysis_enabled": True,
                "frame_analysis_enabled": False,
                "video_analysis_enabled": False,
            },
            False,
        ),
        (
            {
                "media_analysis_enabled": True,
                "frame_analysis_enabled": False,
                "video_analysis_enabled": True,
            },
            True,
        ),
    ],
)
def test_media_requires_literal_opt_in(config, expected):
    assert media_enabled(PipelineContext(project_config=config)) is expected
