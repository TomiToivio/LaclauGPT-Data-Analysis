"""Offline tests for Stage 1 routing, lease fencing and connectivity checks."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from multimodality import connectivity_probe
from multimodality.worker_claims import claim, finish, route


def record(**changes):
    return {
        "_id": "test",
        "source_project": "FI27",
        "source_url": "https://example.org/1",
        "source_text": "synthetic",
        "attachments": [],
        **changes,
    }


class Collection:
    def __init__(self, modified_count=1):
        self.modified_count = modified_count
        self.calls = []

    def update_one(self, query, update):
        self.calls.append((query, update))
        return SimpleNamespace(modified_count=self.modified_count)


def test_routes_fail_closed():
    assert route(record()) == "laskin"
    assert route(record(attachments=[{"type": "video", "ref": "sample.mp4"}])) == "roihu"
    assert route(record(attachments=[{"type": "image", "ref": "sample.jpg"}])) == "laskin"
    assert route(record(attachments=None)) is None
    assert route(record(attachments=[{"type": "unknown", "ref": "sample"}])) is None
    assert route(record(source_project="EP24")) is None
    assert route(record(source_text="")) is None


def test_claim_wrong_worker_does_not_write():
    coll = Collection()
    video = record(attachments=[{"type": "video", "ref": "sample.mp4"}])
    assert claim(coll, video, "laskin") is None
    assert not coll.calls


def test_claim_is_fenced_and_bounded():
    coll = Collection()
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    token = claim(coll, record(), "laskin", now=now)
    query, update = coll.calls[-1]
    assert token and update["$set"]["stage1_execution.token"] == token
    assert query["source_processing_ready"] is False
    assert query["attachments"] == []
    assert query["$and"][0]["$or"][1]["stage1_execution.attempts"] == {"$lt": 3}
    assert query["$and"][1]["$or"][2]["stage1_execution.expires_at"] == {"$lte": now}
    coll.modified_count = 0
    assert claim(coll, record(), "laskin", now=now) is None


def test_completion_is_fenced_and_preserves_module_state():
    coll = Collection()
    assert finish(coll, "test", "lease", result={"analysis": "synthetic"})
    query, update = coll.calls[-1]
    assert query["stage1_execution.token"] == "lease"
    assert "$gt" in query["stage1_execution.expires_at"]
    assert update["$set"]["analysis_results.multimodality"] == {"analysis": "synthetic"}
    assert "source_processing_ready" not in update["$set"]
    coll.modified_count = 0
    assert not finish(coll, "test", "stale")


def test_probe_redacts_and_continues():
    with patch.dict(
        "os.environ",
        {"LACLAUGPT_MONGODB_URI": "private", "LACLAUGPT_REDIS_URL": "private"},
        clear=True,
    ):
        with (
            patch.object(connectivity_probe, "mongo_probe", side_effect=ValueError("secret")),
            patch.object(connectivity_probe, "redis_probe") as redis_call,
            patch("builtins.print") as output,
        ):
            assert connectivity_probe.main([]) == 1
            redis_call.assert_called_once()
            assert "secret" not in str(output.call_args_list)
