"""Pin the copy-only contract of ``tools/repair_content_language.py`` (#816).

The repair exists because a stored result can be blank while the record it came from knows the
language. What it must never do is invent one: a row whose result and record are both blank stays
blank, and an already-labelled row is not rewritten.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "repair_content_language.py"


def _repair():
    spec = importlib.util.spec_from_file_location("repair_content_language", TOOL)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_blank_query_only_targets_blank_untranslated_content_language() -> None:
    module = _repair()
    query = module.blank_query()
    assert query["result.content.language"] == {"$in": [None, ""]}
    assert query["result.content.translated_text"] == {"$in": [None, ""]}


def test_the_result_source_language_is_copied_before_the_records_ledger() -> None:
    module = _repair()
    result = {"source": {"language": "fi"}, "content": {"language": None}}
    record = {"source": {"language": "sv"}}
    assert module.resolve_tag(result, record) == ("fi", "result.source.language")


def test_a_blank_result_language_is_copied_from_the_record() -> None:
    module = _repair()
    result = {"source": {"language": ""}, "content": {"language": None}}
    record = {"source": {"language": "en"}}
    assert module.resolve_tag(result, record) == ("en", "records.source.language")


def test_a_labelled_result_is_left_alone() -> None:
    module = _repair()
    result = {"source": {"language": "fi"}, "content": {"language": "sv"}}
    assert module.resolve_tag(result, {}) == ("sv", "already_labelled")


def test_two_blanks_stay_blank() -> None:
    """The TikTok/Instagram class needs a capture-path decision, not a copy."""
    module = _repair()
    result = {"source": {"platform": "tiktok", "language": ""}, "content": {"language": None}}
    assert module.resolve_tag(result, {"source": {"language": ""}}) == ("", "unknown")


def test_the_summary_counts_origins_and_never_identities() -> None:
    module = _repair()
    rows = [
        ("records.source.language", {"source": {"platform": "rss", "language": ""}}),
        ("records.source.language", {"source": {"platform": "rss", "language": ""}}),
        ("unknown", {"source": {"platform": "tiktok", "language": ""}}),
    ]
    summary = module.summarise(rows)
    assert summary["by_origin"] == {"records.source.language": 2, "unknown": 1}
    assert summary["repairable_by_platform"] == {"rss": 2}
    assert summary["still_unknown_by_platform"] == {"tiktok": 1}
