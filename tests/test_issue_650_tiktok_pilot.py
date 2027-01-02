import hashlib

import pytest

from laclaugpt_data_analysis import tiktok_pilot as pilot
from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.stages.preprocess import preprocess_record


def record():
    return CanonicalRecord.model_validate(
        {
            "source_url": "https://www.tiktok.com/@example/video/1",
            "source": {"platform": "tiktok", "raw_metadata": {"collection_id": pilot.SAMPLE}},
            "content": {
                "media_references": [
                    {
                        "kind": "video",
                        "object_ref": "s3://private/example.mp4",
                        "checksum": hashlib.sha256(b"test").hexdigest(),
                        "metadata": {"byte_size": 4, "download_status": "completed"},
                    }
                ]
            },
        }
    )


@pytest.mark.parametrize("profile", [None, "localhost", "laskin", "unknown", "roihu"])
def test_profile_alone_cannot_run_pilot(monkeypatch, profile):
    monkeypatch.delenv("SLURM_JOB_ID", raising=False)
    if profile is None:
        monkeypatch.delenv("LACLAUGPT_RUNTIME_PROFILE", raising=False)
    else:
        monkeypatch.setenv("LACLAUGPT_RUNTIME_PROFILE", profile)
    with pytest.raises(ValueError, match="Roihu"):
        preprocess_record(record())


def test_verified_media(monkeypatch, tmp_path):
    monkeypatch.setattr(pilot, "require_roihu", lambda: None)
    item = record()
    pilot.check_record(item, materialized=False)
    path = tmp_path / "example.mp4"
    path.write_bytes(b"test")
    item.content.media_references[0].local_ref = str(path)
    pilot.check_record(item)
    path.write_bytes(b"fail")
    with pytest.raises(ValueError, match="integrity"):
        pilot.check_record(item)
    item.content.media_references[0].metadata["download_status"] = "pending"
    with pytest.raises(ValueError, match="verified"):
        pilot.check_record(item, materialized=False)


def test_scoped_queue(monkeypatch):
    monkeypatch.setattr(pilot, "require_roihu", lambda: None)
    query = {"project_id": "ai26", "handoff.status": "ready"}
    assert {"collection_id": pilot.SAMPLE} in pilot.scoped_query(query, "normal")["$nor"]
    scoped = pilot.scoped_query(query, pilot.RUN + "01")
    assert scoped["handoff.collection_id"] == pilot.SAMPLE
    assert scoped["handoff.reason"] == "media_ready"


def test_normal_text():
    preprocess_record(CanonicalRecord(source_url="https://example.org/article"))
