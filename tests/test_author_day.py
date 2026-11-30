import copy

from laclaugpt_data_analysis.author_day import aggregate


def post(url, text, *, author="a", platform="x", date="2026-11-30T10:00:00Z", **meta):
    return {
        "source_url": url, "source_native_ids": {"author_id": author},
        "source": {"platform": platform, "created_at": date, "raw_metadata": meta},
        "content": {"text": text},
    }


def run(records, **kwargs):
    return aggregate(records, project="ai26", dataset="pilot", **kwargs)


def test_group_order_offsets_revision_and_raw_unchanged():
    a = post("https://example.org/1", "First")
    b = post("https://example.org/2", "Second", date="2026-11-30T11:00:00Z")
    raw = [b, a, a]
    before = copy.deepcopy(raw)
    results, rejected = run(raw)
    assert raw == before and not rejected
    assert results == run([a, b])[0]
    document = results[0]
    meta = document["source"]["raw_metadata"]["author_day"]
    assert meta["post_count"] == 2
    for member in meta["posts"]:
        assert document["content"]["text"][member["start_offset"]:member["end_offset"]] == member["text"]
    late = post("https://example.org/3", "Late")
    changed = run(raw + [late])[0][0]
    assert changed["source_url"] == document["source_url"]
    assert changed["source"]["raw_metadata"]["author_day"]["revision"] != meta["revision"]


def test_day_platform_and_author_boundaries():
    rows = [post("a", "one"), post("b", "two", platform="bluesky"),
            post("c", "three", author="b"), post("d", "four", date="2026-12-01T00:00:00Z")]
    assert len(run(rows)[0]) == 4
    assert len(run([post("e", "one", date="2026-11-30T22:00:00Z"),
                    post("f", "two", date="2026-12-01T00:00:00Z")], day_timezone="Europe/Helsinki")[0]) == 1


def test_repost_edit_and_missing_identity():
    a = post("a", "old", edited_at="2026-11-30T10:00:00Z")
    b = post("a", "new", edited_at="2026-11-30T11:00:00Z")
    c = post("c", "third-party claim", is_repost=True)
    d = post("d", "unknown", author="")
    results, rejected = run([a, b, c, d])
    assert len(rejected) == 1
    text = results[0]["content"]["text"]
    assert "new" in text and "old" not in text and "third-party claim" not in text


def test_scope_and_budget():
    a = post("a", "long text")
    b = post("b", "article", platform="rss")
    assert run([a, b], enabled=False)[0] == [a, b]
    assert aggregate([a], project="ep24", dataset="test")[0] == [a]
    results, rejected = run([a, b], max_chars=1)
    assert results == [b] and rejected
