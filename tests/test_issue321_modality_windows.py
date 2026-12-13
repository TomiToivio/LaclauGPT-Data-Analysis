"""Input windows for PDFs, recordings and images (#321 §2).

The budget contract itself lives in `prompt_budget` (#425) and is not duplicated here: these tests
assert the windowing properties that make a partial read reportable — whole pages or none, a bounded
media interval with its duration recorded, one deterministic image, and a coverage flag on everything.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.modality_windows import (
    ImageCandidate,
    ModalityLimits,
    bounded_interval,
    bounded_pages,
    bounded_text,
    plan_item,
    select_image,
)
from laclaugpt_data_analysis.prompt_budget import BudgetError, estimate_tokens

# --------------------------------------------------------------------------- the shared counter


def test_windows_are_priced_by_the_shared_prompt_budget_counter() -> None:
    """One counter for both halves: a window that fits the cap is the same size the budget sees."""
    body = "ideological contestation over artificial intelligence " * 40
    window = bounded_text(body, cap_tokens=estimate_tokens(body))
    assert window.coverage == "full"


# --------------------------------------------------------------------------- text


def test_short_text_is_read_whole_and_says_so() -> None:
    window = bounded_text("A short policy paragraph.", cap_tokens=8_000)
    assert window.coverage == "full"
    assert window.text == "A short policy paragraph."
    assert not window.truncated


def test_long_text_is_a_prefix_with_exact_offsets() -> None:
    body = "sentence about artificial intelligence. " * 2_000
    window = bounded_text(body, cap_tokens=100)
    assert window.coverage == "partial"
    assert window.start_char == 0
    assert window.end_char == len(window.text)
    assert body.startswith(window.text)
    assert window.selected_tokens <= 100 < window.original_tokens


def test_empty_text_is_no_text_not_an_empty_prompt() -> None:
    window = bounded_text("   \n\t ", cap_tokens=8_000)
    assert (window.coverage, window.reason, window.text) == ("none", "no_text", "")


def test_a_zero_cap_records_context_exhaustion() -> None:
    window = bounded_text("some text", cap_tokens=0)
    assert (window.coverage, window.reason) == ("none", "context_exhausted")


def test_a_negative_cap_is_a_declaration_error() -> None:
    with pytest.raises(BudgetError, match="cap_tokens"):
        bounded_text("text", cap_tokens=-1)


# --------------------------------------------------------------------------- pages


def test_pages_within_budget_are_selected_with_their_numbers() -> None:
    window = bounded_pages([(1, "First page."), (2, "Second page.")], cap_tokens=8_000)
    assert window.coverage == "full"
    assert window.page_numbers == (1, 2)
    assert window.omitted_page_numbers == ()


def test_a_page_that_would_exceed_the_cap_is_omitted_whole_never_split() -> None:
    pages = [(1, "short page"), (2, "long page " * 5_000), (3, "another short page")]
    window = bounded_pages(pages, cap_tokens=100)
    assert window.coverage == "partial"
    assert window.page_numbers == (1,)
    assert window.omitted_page_numbers == (2, 3)


def test_a_scanned_pdf_with_no_extractable_text_is_flagged_for_ocr() -> None:
    window = bounded_pages([(1, ""), (2, "   \n  ")], cap_tokens=8_000)
    assert (window.coverage, window.reason) == ("none", "scanned_or_empty")
    assert window.page_numbers == ()


def test_a_first_page_larger_than_the_cap_sends_nothing() -> None:
    window = bounded_pages([(1, "huge " * 50_000)], cap_tokens=50)
    assert (window.coverage, window.reason) == ("none", "first_page_exceeds_cap")


def test_blank_pages_inside_a_document_do_not_count_as_coverage() -> None:
    window = bounded_pages([(1, "text"), (2, ""), (3, "more text")], cap_tokens=8_000)
    assert window.page_numbers == (1, 3)
    assert window.coverage == "partial"
    assert 2 in window.omitted_page_numbers


# --------------------------------------------------------------------------- audio and video


def test_a_long_recording_is_analysed_as_a_bounded_opening_interval() -> None:
    window = bounded_interval(1_800.0, max_seconds=300)
    assert (window.start_seconds, window.end_seconds) == (0.0, 300.0)
    assert window.coverage == "partial"
    assert window.total_seconds == 1_800.0


def test_a_short_recording_is_analysed_whole() -> None:
    window = bounded_interval(120.0, max_seconds=300)
    assert (window.coverage, window.analysed_seconds) == ("full", 120.0)


def test_an_unknown_duration_is_not_analysed_at_all() -> None:
    window = bounded_interval(None, max_seconds=300)
    assert (window.coverage, window.reason) == ("none", "duration_unknown")


def test_an_item_with_no_media_differs_from_an_unknown_duration() -> None:
    assert bounded_interval(0.0, max_seconds=300).reason == "no_media"


def test_media_limits_are_configurable_and_validated() -> None:
    assert ModalityLimits.from_env({"LACLAUGPT_MAX_MEDIA_SECONDS": "120"}).max_media_seconds == 120
    with pytest.raises(BudgetError, match="positive"):
        ModalityLimits(max_media_seconds=0)


# --------------------------------------------------------------------------- images


def test_the_first_nonblank_frame_inside_the_analysed_interval_is_selected() -> None:
    candidates = [
        ImageCandidate(index=0, timestamp_seconds=10.0, is_blank=True),
        ImageCandidate(index=1, timestamp_seconds=20.0),
        ImageCandidate(index=2, timestamp_seconds=30.0),
    ]
    selection = select_image(candidates, analysed_interval=bounded_interval(600.0, max_seconds=300))
    assert selection.selected is not None and selection.selected.index == 1
    assert selection.policy == "first_nonblank_frame_in_analysed_interval"


def test_a_frame_outside_the_analysed_interval_is_not_eligible() -> None:
    selection = select_image(
        [ImageCandidate(index=0, timestamp_seconds=900.0)],
        analysed_interval=bounded_interval(1_800.0, max_seconds=300),
    )
    assert selection.selected is None
    assert selection.reason == "no_eligible_image"


def test_a_post_image_is_the_fallback_when_no_frame_qualifies() -> None:
    candidates = [
        ImageCandidate(index=0, timestamp_seconds=900.0),
        ImageCandidate(index=1, is_post_image=True),
    ]
    selection = select_image(
        candidates, analysed_interval=bounded_interval(1_800.0, max_seconds=300)
    )
    assert selection.selected is not None
    assert selection.policy == "post_image_when_no_frame_selected"


def test_only_one_image_is_selected_by_default_and_the_choice_is_deterministic() -> None:
    candidates = [ImageCandidate(index=i, timestamp_seconds=float(i)) for i in range(5)]
    interval = bounded_interval(60.0, max_seconds=300)
    first = select_image(candidates, analysed_interval=interval)
    second = select_image(list(reversed(candidates)), analysed_interval=interval)
    assert first.selected is not None and first.selected.index == 0
    assert second.selected is not None and second.selected.index == 0
    assert first.considered == 5


# --------------------------------------------------------------------------- the bundle


def test_text_and_pages_are_alternatives_not_additions() -> None:
    with pytest.raises(BudgetError, match="not both"):
        plan_item(cap_tokens=1_000, text="a", pages=[(1, "a")])


def test_a_readable_item_is_analysable_and_carries_its_record() -> None:
    plan = plan_item(cap_tokens=8_000, text="Some analysis text.")
    assert plan.analysable
    assert plan.as_record()["text"]["coverage"] == "full"


def test_an_item_with_nothing_to_read_is_not_analysable() -> None:
    plan = plan_item(cap_tokens=8_000, text="   ")
    assert not plan.analysable


def test_a_media_excerpt_is_recorded_on_the_item() -> None:
    plan = plan_item(cap_tokens=1_000, text="x", duration_seconds=1_200.0)
    assert plan.media is not None and plan.media.coverage == "partial"
    assert "media_excerpt_only" in plan.notes


def test_a_scanned_pdf_is_recorded_as_requiring_ocr_or_review() -> None:
    plan = plan_item(cap_tokens=1_000, pages=[(1, "")])
    assert not plan.analysable
    assert "ocr_required_or_empty" in plan.notes
