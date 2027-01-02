"""Recover transcripts, frame observations and source identity from historical wide rows."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..canonical import (
    CanonicalRecord,
    ContentSection,
    FrameReference,
    OcrObservation,
    RawCaptureSection,
    SourceSection,
    Transcript,
)
from ..research_record import ensure_research_layers
from .missing_values import _none_if_blank, _scalar


def from_ep24_legacy(row: Mapping[str, Any]) -> CanonicalRecord:
    """Losslessly import an EP24-era researcher dataframe row into the new record."""
    source_url = _scalar(row.get("source_url") or row.get("video_url"))
    if not source_url:
        author = _scalar(row.get("authorUniqueId") or row.get("author_username"))
        video_id = _scalar(
            row.get("videoId")
            or row.get("video_id")
            or row.get("video_filename")
            or row.get("new_id")
        )
        source_url = f"tiktok:{author}:{video_id}" if author else f"legacy:{video_id}"

    transcript_text = _scalar(row.get("whisper_transcript") or row.get("whisperResult"))
    transcript: list[Transcript] = []
    if transcript_text:
        transcript.append(
            Transcript(
                id="transcript_1",
                text=transcript_text,
                language=_none_if_blank(row.get("whisper_language")),
                translated_text=_none_if_blank(row.get("whisper_translated")),
                provider="whisper",
            )
        )

    ocr: list[OcrObservation] = []
    frames: list[FrameReference] = []
    # The historical layout has six numbered slots at 30-second intervals.
    # Keep each original slot's time even when earlier observations are missing.
    for index in range(1, 7):
        timestamp = float((index - 1) * 30)
        ocr_text = _scalar(row.get(f"ocr_{index}"))
        frame_analysis = _scalar(row.get(f"frame_analysis_{index}") or row.get(f"frame_{index}"))
        frame_id = f"frame_{index}"
        if ocr_text or frame_analysis:
            frames.append(
                FrameReference(
                    id=frame_id,
                    timestamp_seconds=timestamp,
                    description=frame_analysis or None,
                )
            )
        if ocr_text:
            ocr.append(
                OcrObservation(
                    id=f"ocr_{index}",
                    text=ocr_text,
                    frame_ref=frame_id,
                    timestamp_seconds=timestamp,
                )
            )

    native_ids = {
        key: _scalar(row.get(key))
        for key in ("videoId", "video_id", "video_filename", "new_id", "old_id")
        if _scalar(row.get(key))
    }
    legacy = {str(key): value for key, value in row.items() if _scalar(value)}
    canonical = CanonicalRecord(
        source_url=source_url,
        source_native_ids=native_ids,
        raw_capture=RawCaptureSection(
            payload=dict(row),
            content_type="text/csv-row",
            metadata={
                "preservation": "legacy-dataframe-row",
                "warning": "This is the historical dataframe row, not the original platform API payload.",
            },
        ),
        source=SourceSection(
            platform=_scalar(row.get("source_type")) or "tiktok",
            source_type=_scalar(row.get("source_type")),
            author=_scalar(row.get("authorUniqueId") or row.get("author_username")),
            language=_scalar(row.get("language") or row.get("whisper_language")),
            country=_scalar(row.get("country")),
            raw_metadata={
                "account_type": row.get("account_type"),
                "political_preference": row.get("political_preference"),
                "profile_name": row.get("profile_name"),
            },
        ),
        content=ContentSection(
            text=_scalar(row.get("videoDescription") or row.get("text")),
            transcripts=transcript,
            ocr=ocr,
            frames=frames,
        ),
        legacy=legacy,
    )
    summary = _scalar(row.get("summary_analysis"))
    if summary:
        canonical.analysis.summary = summary
        canonical.analysis.status = "analyzed"
    return ensure_research_layers(canonical)
