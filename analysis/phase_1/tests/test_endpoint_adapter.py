import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from analysis.phase_1.social_semiotics import Phase1Store, SourceItem, run_phase_1
from analysis.phase_1.social_semiotics.inference import analyze_endpoint


@pytest.mark.parametrize("kind", [None, "image", "video"])
def test_endpoint_payload(tmp_path: Path, kind):
    media = tmp_path / ("clip.mp4" if kind == "video" else "image.jpg")
    media.write_bytes(b"fixture")
    reply = {"choices": [{"message": {"content": "observed"}, "finish_reason": "stop"}]}
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=io.BytesIO(json.dumps(reply).encode()),
    ) as send:
        assert (
            analyze_endpoint(
                "prompt",
                str(media) if kind else "source text",
                base_url="https://example.invalid/v1",
                model="test",
                media_kind=kind,
            )
            == "observed"
        )
        request = send.call_args.args[0]
        payload = json.loads(request.data)
        content = payload["messages"][1]["content"]
        assert request.full_url == "https://example.invalid/v1/chat/completions"
        assert len(content) == (2 if kind else 1)
        if kind:
            assert content[1]["type"] == f"{kind}_url"
        else:
            assert content[0]["text"] == "source text"


def test_image_without_caption(tmp_path: Path):
    item = SourceItem(source_id="1", project_id="ai26", image_path="image.jpg")
    result = run_phase_1(
        item,
        Phase1Store(tmp_path / "test.sqlite"),
        analyze=lambda prompt, media: "Visible representation of a synthetic event. " * 5,
    )
    assert result.analysis
    assert not result.failed
