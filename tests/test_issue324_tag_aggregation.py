"""Analysis aggregates the unified tag views: per tag, arena and language (#324).

The owner's view rule is one tag at a time, and a record that carries
FI + AI + EU appears in all three views. Aggregation therefore states each
view's count *with its denominators* (distinct records seen, tagged,
untagged) so that overlapping tag totals are visible instead of being
presented as a pool nobody can divide.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.ai26_items import VALID_TAGS, aggregate_tag_views


def _record(source_url: str, *, tags=None, content=None, source=None) -> dict:
    return {
        "source_url": source_url,
        "project_id": "ai26",
        "tags": list(tags or []),
        "content": content or {},
        "source": source or {},
    }


def test_each_record_is_counted_once_per_tag_view() -> None:
    """A record tagged FI + AI + EU counts in all three views; tag totals overlap."""
    records = [
        _record("https://a", tags=["FI", "AI", "EU"], source={}),
        _record("https://b", tags=["AI"], source={}),
    ]
    report = aggregate_tag_views(records)
    assert report["by_tag"]["AI"] == 2
    assert report["by_tag"]["FI"] == 1
    assert report["by_tag"]["EU"] == 1
    assert report["by_tag"]["HU"] == 0  # present, so view cells are complete
    assert report["denominator"]["records"] == 2
    assert report["denominator"]["tagged"] == 2
    assert report["denominator"]["untagged"] == 0


def test_untagged_records_are_counted_in_the_denominator_only() -> None:
    report = aggregate_tag_views([_record("https://u", tags=[])])
    assert report["denominator"] == {"records": 1, "tagged": 0, "untagged": 1}
    assert all(count == 0 for count in report["by_tag"].values())


def test_duplicate_source_urls_are_counted_once() -> None:
    records = [
        _record("https://same", tags=["FI"]),
        _record("https://same", tags=["FI"]),
        _record("https://other", tags=["FI"]),
    ]
    report = aggregate_tag_views(records)
    assert report["denominator"]["records"] == 2
    assert report["by_tag"]["FI"] == 2


def test_records_without_source_url_are_skipped() -> None:
    report = aggregate_tag_views([{"tags": ["FI"]}])
    assert report["denominator"]["records"] == 0


def test_arena_uses_the_boundary_contract_and_unknown_is_failed_closed() -> None:
    report = aggregate_tag_views(
        [
            _record("https://g", tags=["AI"], source={"raw_metadata": {"arena": "grassroots"}}),
            _record("https://e", tags=["AI"], source={"arena": "elite"}),  # legacy spelling
            _record("https://u", tags=["AI"], source={"arena": ""}),
        ]
    )
    assert report["by_arena"] == {"grassroots": 1, "elites": 1, "unknown": 1}


def test_arena_overlap_is_stated_when_a_record_declares_more_than_one() -> None:
    record = _record("https://o", tags=["AI"], source={"arenas": ["parliamentary", "grassroots"]})
    report = aggregate_tag_views([record])
    assert report["by_arena"] == {"parliamentary": 1, "grassroots": 1}
    assert report["arena_overlap"] == 1


def test_language_falls_back_content_then_source_then_unknown() -> None:
    report = aggregate_tag_views(
        [
            _record("https://c", tags=["FI"], content={"language": "fi"}),
            _record("https://s", tags=["HU"], content={}, source={"language": "hu"}),
            _record("https://x", tags=["AI"], content={}, source={}),
        ]
    )
    assert report["by_language"] == {"fi": 1, "hu": 1, "unknown": 1}


def test_non_canonical_tags_never_create_a_view() -> None:
    records = [
        _record("https://bad", tags=["FI", "NOPE"]),
        _record("https://good", tags=["FI"]),
    ]
    report = aggregate_tag_views(records)
    assert set(report["by_tag"]) == set(VALID_TAGS)
    assert report["by_tag"]["FI"] == 2


def test_cli_aggregate_does_not_require_out() -> None:
    """The flag path is accepted; without a Mongo URI the CLI fails on the URI check, not on --out."""
    import os

    old = os.environ.get("LACLAUGPT_MONGODB_URI")
    os.environ.pop("LACLAUGPT_MONGODB_URI", None)
    try:
        from laclaugpt_data_analysis import ai26_items

        with pytest.raises(SystemExit) as excinfo:
            ai26_items.main(["--aggregate", "--scan", "5"])
        assert excinfo.value.code != 0
    finally:
        if old is not None:
            os.environ["LACLAUGPT_MONGODB_URI"] = old


def test_repeated_tag_does_not_inflate_overlapping_views() -> None:
    report = aggregate_tag_views([_record("https://a", tags=["AI", "FI", "AI", {}, None])])
    assert report["by_tag"]["AI"] == report["by_tag"]["FI"] == 1
    assert report["denominator"] == {"records": 1, "tagged": 1, "untagged": 0}


@pytest.mark.parametrize("value", ["AI", 42, {"AI": True}])
def test_malformed_tag_container_stays_in_denominator(value) -> None:
    report = aggregate_tag_views([{"source_url": "https://a", "tags": value}])
    assert sum(report["by_tag"].values()) == 0
    assert report["denominator"] == {"records": 1, "tagged": 0, "untagged": 1}
