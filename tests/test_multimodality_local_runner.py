"""Offline tests for the bounded TikTok runner."""

from multimodality.run_pipeline import eligible, identity, timestamps


def test_project_platform_selection():
    record = {
        "source_project": "FI27",
        "source_type": "tiktok",
        "source_url": "https://example.org/1",
    }
    assert eligible(record, "fi27")
    assert not eligible(record, "ai26")
    assert not eligible({**record, "source_type": "rss"}, "fi27")
    assert not eligible({**record, "source_url": ""}, "fi27")


def test_nested_record():
    assert eligible(
        {
            "project_id": "ai26",
            "source": {"platform": "tiktok"},
            "source_url": "https://example.org/1",
        },
        "ai26",
    )


def test_keyframes_only_and_bounded():
    analysis = "00:00:01.000\n## Keyframe selection\n- 00:00:03.250\n- 00:00:03.250\n- 00:00:12.000"
    assert timestamps(analysis, 10) == [3.25]
    assert timestamps("00:00:01.000", 10) == []


def test_identity_is_project_isolated():
    assert identity("ai26", "url") != identity("fi27", "url")
