"""Input windows for non-text modalities, priced by the shared prompt budget (#321 §2).

The budget contract already exists in :mod:`laclaugpt_data_analysis.prompt_budget` (issue #425): a
48k prompt split into labelled sections, each capped, each with a truncation marker. This module does
not re-implement it and does not define a second token counter — it imports
``prompt_budget.estimate_tokens`` and ``prompt_budget.BudgetError`` so that one number, produced one
way, decides both the section allocation and the window below.

What was missing is the step *before* a section exists. A PDF, a recording and a post image are not
strings until something decides which part of them is being analysed, and #321 §2 asks for that
decision to be bounded, deterministic and recorded:

* **PDFs** arrive as pages, not as one blob. Pages are selected whole — never split — because half a
  page reads as a complete sentence and becomes a quotation the source does not contain. A PDF with
  no extractable text is reported as ``scanned_or_empty``, the cue for local OCR or human review.
* **Audio and video** are analysed as a bounded opening interval (300 s by default), with the total
  duration and the analysed interval both recorded. An unknown duration is *not* a licence to analyse
  everything: it is refused, because a limit that cannot be applied is not a limit.
* **Images** are limited to one per item, chosen by a documented deterministic rule inside the
  analysed interval, so the picture captions the part of the item that was actually examined.

Every window carries a coverage flag and the reason, so a partial read cannot be reported as a full
one. The selection rules are deliberately mechanical (prefix, leading pages, first non-blank frame):
semantic selection is a separate, reviewable decision, and two runs over the same item must agree.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from laclaugpt_data_analysis.prompt_budget import BudgetError, estimate_tokens

#: New limits introduced here. They have no counterpart in the section budget, because the section
#: budget never sees a duration or a frame. 300 s and one image are #321's proposed initial values.
DEFAULT_MAX_MEDIA_SECONDS = 300
DEFAULT_MAX_IMAGES = 1

ENV_MAX_MEDIA_SECONDS = "LACLAUGPT_MAX_MEDIA_SECONDS"
ENV_MAX_IMAGES = "LACLAUGPT_MAX_IMAGES"


@dataclass(frozen=True, slots=True)
class ModalityLimits:
    """Limits on the non-text part of an item. Text length is decided by the prompt budget."""

    max_media_seconds: int = DEFAULT_MAX_MEDIA_SECONDS
    max_images: int = DEFAULT_MAX_IMAGES

    def __post_init__(self) -> None:
        if self.max_media_seconds <= 0:
            raise BudgetError("max_media_seconds must be positive")
        if self.max_images < 0:
            raise BudgetError("max_images must not be negative")

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> ModalityLimits:
        """Read modality limits from environment variables (or test override dict).

        Uses ``LACLAUGPT_MAX_MEDIA_SECONDS`` and ``LACLAUGPT_MAX_IMAGES`` by default;
        raises :class:`BudgetError` on invalid values. An empty dict returns the 
        configured defaults.
        """
        source = os.environ if env is None else env
        values: dict[str, int] = {}
        for name, env_name in (
            ("max_media_seconds", ENV_MAX_MEDIA_SECONDS),
            ("max_images", ENV_MAX_IMAGES),
        ):
            raw = source.get(env_name)
            if raw in (None, ""):
                continue
            try:
                values[name] = int(str(raw).strip())
            except ValueError as exc:
                raise BudgetError(f"{env_name}={raw!r} is not an integer") from exc
        return cls(**values) if values else cls()


# --------------------------------------------------------------------------- text


@dataclass(frozen=True, slots=True)
class TextWindow:
    """The part of a text an analysis was given, with enough metadata to refuse a full-read claim."""

    text: str
    coverage: str
    reason: str
    original_tokens: int
    selected_tokens: int
    start_char: int
    end_char: int

    @property
    def truncated(self) -> bool:
        """Whether this window exceeded its configured limits and was clipped."""
        return self.coverage == "partial"

    def as_record(self) -> dict[str, Any]:
        """Return this window's fields as a flat dict for coverage dashboards."""
        return asdict(self)


def bounded_text(text: str, *, cap_tokens: int) -> TextWindow:
    """Take a deterministic leading window that fits ``cap_tokens``.

    Selection is a prefix, not a summary: reproducible, order-preserving, and impossible to mistake
    for a judgement about which sentences matter. Empty input and a zero cap both produce
    ``coverage: none`` with a reason, never a silent empty prompt.
    """
    if cap_tokens < 0:
        raise BudgetError("cap_tokens must not be negative")
    body = text or ""
    total = estimate_tokens(body)
    if not body.strip():
        return TextWindow("", "none", "no_text", 0, 0, 0, 0)
    if cap_tokens == 0:
        return TextWindow("", "none", "context_exhausted", total, 0, 0, 0)
    if total <= cap_tokens:
        return TextWindow(body, "full", "within_budget", total, total, 0, len(body))
    # Bisect on characters: the estimate is monotonic in prefix length, and slicing keeps exact
    # offsets into the stored source instead of a token-level reconstruction that would not round-trip.
    low, high, best = 0, len(body), 0
    while low <= high:
        middle = (low + high) // 2
        if estimate_tokens(body[:middle]) <= cap_tokens:
            best, low = middle, middle + 1
        else:
            high = middle - 1
    selected = body[:best]
    return TextWindow(
        selected, "partial", "cap_exceeded", total, estimate_tokens(selected), 0, best
    )


# --------------------------------------------------------------------------- pages


@dataclass(frozen=True, slots=True)
class PageWindow:
    """Selected pages of an extracted PDF, keeping the page numbers that make a citation checkable."""

    pages: tuple[tuple[int, str], ...]
    coverage: str
    reason: str
    page_numbers: tuple[int, ...]
    omitted_page_numbers: tuple[int, ...]
    original_tokens: int
    selected_tokens: int

    def as_record(self) -> dict[str, Any]:
        """Return page coverage metadata as a flat dict for dashboards."""
        return {
            "coverage": self.coverage,
            "reason": self.reason,
            "page_numbers": list(self.page_numbers),
            "omitted_page_numbers": list(self.omitted_page_numbers),
            "original_tokens": self.original_tokens,
            "selected_tokens": self.selected_tokens,
        }


def bounded_pages(pages: Iterable[tuple[int, str]], *, cap_tokens: int) -> PageWindow:
    """Select leading *whole* pages until the cap is reached.

    A page with no substantive text is not evidence: an extracted-but-blank page is what a scanned
    PDF looks like after naive extraction, and counting it as read is the failure ``scanned_or_empty``
    exists to prevent.
    """
    if cap_tokens < 0:
        raise BudgetError("cap_tokens must not be negative")
    ordered = [(int(number), text or "") for number, text in pages]
    substantive = [(number, text) for number, text in ordered if text.strip()]
    if not substantive:
        return PageWindow((), "none", "scanned_or_empty", (), tuple(n for n, _ in ordered), 0, 0)
    total = sum(estimate_tokens(text) for _, text in substantive)
    if cap_tokens == 0:
        return PageWindow(
            (), "none", "context_exhausted", (), tuple(n for n, _ in ordered), total, 0
        )
    selected: list[tuple[int, str]] = []
    used = 0
    for number, text in substantive:
        cost = estimate_tokens(text)
        if used + cost > cap_tokens:
            break
        selected.append((number, text))
        used += cost
    if not selected:
        # The first page alone exceeds the cap: send nothing rather than a fragment of page one.
        return PageWindow(
            (), "none", "first_page_exceeds_cap", (), tuple(n for n, _ in ordered), total, 0
        )
    chosen = {number for number, _ in selected}
    omitted = tuple(n for n, _ in ordered if n not in chosen)
    coverage = "partial" if omitted else "full"
    reason = "cap_exceeded" if omitted else "within_budget"
    return PageWindow(
        tuple(selected), coverage, reason, tuple(n for n, _ in selected), omitted, total, used
    )


# --------------------------------------------------------------------------- audio and video


@dataclass(frozen=True, slots=True)
class MediaWindow:
    """The analysed interval of an audio or video item."""

    start_seconds: float
    end_seconds: float
    total_seconds: float
    analysed_seconds: float
    coverage: str
    reason: str

    def as_record(self) -> dict[str, Any]:
        """Return media coverage metadata as a flat dict for dashboards."""
        return asdict(self)


def bounded_interval(duration_seconds: float | None, *, max_seconds: int) -> MediaWindow:
    """The leading interval an analysis may watch or transcribe.

    An unknown duration is recorded as ``duration_unknown`` with zero analysed seconds rather than
    analysed in full: the excerpt is the *opening* of the item, which differs from "the important 300
    seconds" and is reported as an excerpt.
    """
    if duration_seconds is None:
        return MediaWindow(0.0, 0.0, 0.0, 0.0, "none", "duration_unknown")
    if duration_seconds <= 0:
        return MediaWindow(0.0, 0.0, 0.0, 0.0, "none", "no_media")
    end = min(float(duration_seconds), float(max_seconds))
    coverage = "full" if end >= float(duration_seconds) else "partial"
    return MediaWindow(
        0.0,
        end,
        float(duration_seconds),
        end,
        coverage,
        "within_budget" if coverage == "full" else "cap_exceeded",
    )


# --------------------------------------------------------------------------- images


@dataclass(frozen=True, slots=True)
class ImageCandidate:
    """One frame or post image offered to a multimodal prompt."""

    index: int
    timestamp_seconds: float | None = None
    is_blank: bool = False
    is_post_image: bool = False


@dataclass(frozen=True, slots=True)
class ImageSelection:
    """The deterministic outcome of image selection for a multimodal prompt window.

    Records which candidate was chosen (if any), the selection policy applied,
    the reason in plain language, and how many candidates were considered. Used
    by stage coverage dashboards to verify that not every item had an image.
    """
    selected: ImageCandidate | None
    policy: str
    reason: str
    considered: int

    def as_record(self) -> dict[str, Any]:
        """Return image selection outcome as a flat dict for dashboards."""
        return {
            "selected_index": None if self.selected is None else self.selected.index,
            "selected_timestamp_seconds": None
            if self.selected is None
            else self.selected.timestamp_seconds,
            "policy": self.policy,
            "reason": self.reason,
            "considered": self.considered,
        }


POLICY_FRAME = "first_nonblank_frame_in_analysed_interval"
POLICY_POST_IMAGE = "post_image_when_no_frame_selected"


def select_image(
    candidates: Sequence[ImageCandidate],
    *,
    analysed_interval: MediaWindow | None = None,
    max_images: int = DEFAULT_MAX_IMAGES,
) -> ImageSelection:
    """Choose at most ``max_images`` images, deterministically, and say which rule chose them.

    Frames outside the analysed interval are not eligible: a still from minute 40 of a video whose
    first 300 seconds were the evidence would caption the analysis with something never examined.
    Blankness comes from the caller's own flags rather than pixel heuristics here, so the rule stays
    testable; a post image is the fallback for a still-image post.
    """
    if max_images <= 0:
        return ImageSelection(None, "none", "images_disabled", 0)
    frames: list[ImageCandidate] = []
    post_images: list[ImageCandidate] = []
    for candidate in candidates:
        if candidate.is_blank:
            continue
        if candidate.is_post_image:
            post_images.append(candidate)
            continue
        if analysed_interval is not None:
            if candidate.timestamp_seconds is None:
                continue
            if not (
                analysed_interval.start_seconds
                <= candidate.timestamp_seconds
                <= analysed_interval.end_seconds
            ):
                continue
        frames.append(candidate)
    eligible = sorted(frames, key=lambda item: (item.timestamp_seconds or 0.0, item.index))
    if eligible:
        return ImageSelection(eligible[0], POLICY_FRAME, "frame_in_interval", len(candidates))
    if post_images:
        return ImageSelection(
            sorted(post_images, key=lambda item: item.index)[0],
            POLICY_POST_IMAGE,
            "post_image",
            len(candidates),
        )
    return ImageSelection(None, POLICY_FRAME, "no_eligible_image", len(candidates))


# --------------------------------------------------------------------------- the bundle


@dataclass(frozen=True, slots=True)
class ItemWindows:
    """Every window one item's analysis may see, plus the notes that travel with them."""

    text: TextWindow | None = None
    pages: PageWindow | None = None
    media: MediaWindow | None = None
    image: ImageSelection | None = None
    notes: tuple[str, ...] = ()

    @property
    def analysable(self) -> bool:
        """False when the item yielded nothing a model could be asked about."""
        for window in (self.text, self.pages):
            if window is not None and window.coverage == "none":
                return False
        return self.text is not None or self.pages is not None

    def as_record(self) -> dict[str, Any]:
        """Build the composite multi-layer record for dashboard and audit queries."""
        record: dict[str, Any] = {"analysable": self.analysable, "notes": list(self.notes)}
        if self.text is not None:
            record["text"] = self.text.as_record()
        if self.pages is not None:
            record["pages"] = self.pages.as_record()
        if self.media is not None:
            record["media"] = self.media.as_record()
        if self.image is not None:
            record["image"] = self.image.as_record()
        return record


def plan_item(
    *,
    cap_tokens: int,
    limits: ModalityLimits | None = None,
    text: str | None = None,
    pages: Iterable[tuple[int, str]] | None = None,
    duration_seconds: float | None = None,
    image_candidates: Sequence[ImageCandidate] | None = None,
) -> ItemWindows:
    """Apply the windows to one item.

    ``cap_tokens`` comes from the prompt budget, not from here: the caller resolves the model's
    context and the section allocation once and passes the resulting number. Text and pages are
    alternatives, not additions — a PDF arrives as pages and is priced once.
    """
    if text is not None and pages is not None:
        raise BudgetError(
            "give text or pages, not both: they are alternative renditions of one item"
        )
    active = limits or ModalityLimits()
    notes: list[str] = []
    text_window = bounded_text(text, cap_tokens=cap_tokens) if text is not None else None
    page_window = bounded_pages(pages, cap_tokens=cap_tokens) if pages is not None else None
    media_window = (
        bounded_interval(duration_seconds, max_seconds=active.max_media_seconds)
        if duration_seconds is not None
        else None
    )
    if media_window is not None and media_window.coverage == "partial":
        notes.append("media_excerpt_only")
    if media_window is not None and media_window.reason == "duration_unknown":
        notes.append("media_duration_unknown")
    image_selection = (
        select_image(image_candidates, analysed_interval=media_window, max_images=active.max_images)
        if image_candidates is not None
        else None
    )
    if page_window is not None and page_window.reason == "scanned_or_empty":
        notes.append("ocr_required_or_empty")
    return ItemWindows(
        text=text_window,
        pages=page_window,
        media=media_window,
        image=image_selection,
        notes=tuple(notes),
    )


__all__ = [
    "DEFAULT_MAX_IMAGES",
    "DEFAULT_MAX_MEDIA_SECONDS",
    "ImageCandidate",
    "ImageSelection",
    "ItemWindows",
    "MediaWindow",
    "ModalityLimits",
    "PageWindow",
    "TextWindow",
    "bounded_interval",
    "bounded_pages",
    "bounded_text",
    "plan_item",
    "select_image",
]
