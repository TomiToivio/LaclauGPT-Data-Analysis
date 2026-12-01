import json
import shutil
import subprocess

import pytest
from analysis.phase_1.social_semiotics.database import Database
from analysis.phase_1.social_semiotics.models import SocialSemiotics, Source
from analysis.phase_1.social_semiotics.runner import run

from laclaugpt_data_analysis.llm.base import LLMCallProvenance, LLMResponse


class Fake:
    def __init__(self):
        self.calls = []
        self.fail = False

    def chat(self, request):
        self.calls.append(request)
        content = "Observed a sign."
        if "Schema:" in request.system:
            content = (
                "invalid"
                if self.fail
                else SocialSemiotics(
                    description="Observed a sign.",
                    actors=[],
                    events=[],
                    signs=["sign"],
                    political_content=[],
                    ideological_content=[],
                    uncertainty=[],
                ).model_dump_json()
            )
        return LLMResponse(
            content,
            LLMCallProvenance("local", request.model, request.model, "local", request.model),
        )


@pytest.mark.parametrize("modality", ["text", "image", "video"])
def test_pipeline(tmp_path, modality):
    source = Source(
        source_url="https://example.invalid/1",
        source_id="1",
        projects=["AI26", "FI27"],
        text="Synthetic source",
    )
    if modality == "image":
        path = tmp_path / "image.jpg"
        path.write_bytes(b"synthetic fake provider fixture")
        source.image = str(path)
    if modality == "video":
        if not shutil.which("ffmpeg"):
            pytest.skip("ffmpeg unavailable")
        path = tmp_path / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=red:s=64x64:d=1",
                "-pix_fmt",
                "yuv420p",
                str(path),
            ],
            check=True,
            capture_output=True,
        )
        source.video = str(path)
    fake, video = Fake(), Fake()
    db = Database(tmp_path / "test.sqlite")
    result = run(source, db, tmp_path / "media", fake, "text", lambda _: video, "video")
    assert result.steps["5"].status == "complete", result
    assert result.steps["2"].status == ("skipped" if modality == "text" else "complete")
    assert result.steps["3"].status == ("complete" if modality == "video" else "skipped")
    assert len(video.calls) == int(modality == "video")
    assert result.source.projects == ["AI26", "FI27"]
    assert result.steps["5"].output["structured"]["signs"] == ["sign"]
    count = len(fake.calls)
    db.close()
    db = Database(tmp_path / "test.sqlite")
    assert run(source, db, tmp_path / "media", fake, "text", lambda _: video, "video") == result
    assert len(fake.calls) == count
    db.close()


def test_retry_validation_failure(tmp_path):
    fake = Fake()
    fake.fail = True
    source = Source(source_url="https://example.invalid/2", source_id="2", text="test")
    db = Database(tmp_path / "test.sqlite")
    result = run(source, db, tmp_path, fake, "text", None, "")
    assert result.steps["5"].status == "error"
    fake.fail = False
    result = run(source, db, tmp_path, fake, "text", None, "")
    assert len(fake.calls) == 3
    assert result.steps["5"].status == "complete"
    assert json.loads(result.model_dump_json())["source"]["source_id"] == "2"
    db.close()
