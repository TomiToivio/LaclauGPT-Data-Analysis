"""Synthetic live scheduling and post-sample candidate checks (#767)."""

from datetime import datetime, timezone

from laclaugpt_data_analysis.ai26_candidate_filter import candidate, model_candidate
from laclaugpt_data_analysis.live_scheduling import NEWEST_SORT, ModalityQueue, recent_query
from laclaugpt_data_analysis.task_queue.models import ClaimedTask, TaskEnvelope

KEYWORDS = {
    "fi": ["tekoäly*", "eduskun*", "vasemmistoliit*"],
    "en": ["ai", "artificial intelligence"],
}


def record(language, title="", description="", author="synthetic", hashtags=None):
    return {
        "content": {"language": language, "title": title, "description": description},
        "source": {
            "platform": "synthetic",
            "author": author,
            "raw_metadata": {"hashtags": hashtags or []},
        },
    }


def test_keyword_scope_and_unlisted_privacy():
    fi = candidate(record("fi", "Eduskunnassa"), KEYWORDS, {})
    assert fi["decision"] == "relevant"
    assert fi["arena"] == "grassroots" and fi["privacy_review_required"]
    assert candidate(record("en", "Parliament"), KEYWORDS, {})["decision"] == "pending_model"
    assert (
        candidate(record("en", description="AI research"), KEYWORDS, {})["decision"] == "relevant"
    )
    assert candidate(record("en", "rain"), KEYWORDS, {})["decision"] == "pending_model"
    assert candidate(record("fi", hashtags=["tekoäly"]), KEYWORDS, {})["decision"] == "relevant"
    assert candidate(record("sv", "AI"), KEYWORDS, {})["decision"] == "pending_review"


def test_approved_account_and_news_exception():
    approved = {
        ("synthetic", "synthetic"): {"arena": "parliamentary", "public_role_verified": True}
    }
    item = record("fi", "Weather")
    assert candidate(item, KEYWORDS, approved)["reason"] == "approved_account"
    assert candidate(item, KEYWORDS, approved, mainstream_news=True)["decision"] == "pending_model"


def test_model_miss_and_privacy_guard():
    class Fake:
        model = "d3:4b"
        cloud = False

        def choose(self, state, instructions):
            assert "Language: fi" in state
            assert "Finnish-language" in instructions
            return {"label": "relevant", "probabilities": {"relevant": 0.9, "non_relevant": 0.1}}

    item = record("fi", "Keskustelu")
    initial = candidate(item, KEYWORDS, {})
    result = model_candidate(item, initial, Fake())
    assert result["decision"] == "relevant" and result["prompt_version"] == "v2"
    fake = Fake()
    fake.cloud = True
    assert model_candidate(item, initial, fake)["reason"] == "cloud_privacy_guard"


def test_recent_query_preserves_existing_scope_and_has_no_capture_date_sort():
    now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
    base = {"project_id": "ai26", "handoff.status": "ready"}
    query = recent_query(base, now=now, route="video")
    assert query["$and"][0] == base
    assert query["$and"][1]["handoff.published_at"]["$gte"] == "2026-12-01T12:00:00+00:00"
    assert NEWEST_SORT == [("handoff.published_at", -1), ("source_url", 1)]
    assert "content.media_references.0" in recent_query(base, now=now, route="text")["$and"][2]


def test_modality_queue_video_first_even_when_text_is_pending():
    class FakeQueue:
        def __init__(self, task=None):
            self.task = task
            self.acks = []

        def claim(self):
            if self.task is None:
                return None
            task, self.task = self.task, None
            return ClaimedTask("1", task)

        def reclaim(self, *, min_idle_ms):
            return None

        def ack(self, message):
            self.acks.append(message)

    task = TaskEnvelope(
        "task",
        "key",
        "ai26",
        "run",
        "analyze-record",
        "https://example.invalid/synthetic",
        "1",
        "config",
        "book",
    )
    text, video = FakeQueue(task), FakeQueue(task)
    queue = ModalityQueue(text, video, lambda _: "video")
    first = queue.reclaim(min_idle_ms=100)
    assert first is not None and first.message_id == "video:1"
    queue.ack(first.message_id)
    assert video.acks == ["1"] and text.acks == []
    second = queue.claim()
    assert second is not None and second.message_id == "text:1"


def test_all_declared_attachments_use_priority_stream():
    now = datetime(2026, 12, 14, tzinfo=timezone.utc)
    assert recent_query({}, now=now, route="video")["$and"][2] == {
        "content.media_references.0": {"$exists": True}
    }
    assert recent_query({}, now=now, route="text")["$and"][2] == {
        "content.media_references.0": {"$exists": False}
    }


def test_canary_uses_publication_date_not_insertion_order():
    from laclaugpt_data_analysis.ai26_items import iter_records

    class Cursor:
        def sort(self, spec):
            assert spec == [("handoff.published_at", -1), ("source_url", 1)]
            return self

        def limit(self, count):
            assert count == 10
            return []

    class Collection:
        def find(self, query, projection):
            assert query["project_id"] == query["collection_id"] == "ai26"
            assert query["handoff.status"] == "ready"
            assert query["content.media_references.0"] == {"$exists": False}
            bounds = query["handoff.published_at"]
            from datetime import timedelta

            assert datetime.fromisoformat(bounds["$lte"]) - datetime.fromisoformat(
                bounds["$gte"]
            ) == timedelta(days=7)
            return Cursor()

    assert list(iter_records(Collection(), scan=10)) == []
