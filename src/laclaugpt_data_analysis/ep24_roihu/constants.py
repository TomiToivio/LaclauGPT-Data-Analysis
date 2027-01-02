"""Survey constants for the EP24 Roihu runner (#1049).

Model and prompt versions, the stage order (`STAGES`), the row text/OCR/media/URL
field lists and the political pre-analysis keys.  No logic lives here.
"""

from __future__ import annotations

from pathlib import Path

DEFAULT_MODEL = "gemma4:12b"
DEFAULT_PRIVATE_ROOT = Path("data/private/ep24")
PROMPT_VERSION = "ep24-phase1-multimodal-v2"
PREANALYSIS_PROMPT_VERSION = "social-semiotic-preanalysis.v2"
STAGES = (
    "normalize",
    "media",
    "representations",
    "preanalysis",
    "analysis",
    "phase2",
    "postprocess",
)
TEXT_FIELDS = (
    "caption",
    "text",
    "description",
    "source_recording",
    "whisper_transcript",
    "whisper_translated",
    "summary_analysis",
)
OCR_FIELDS = ("ocr_1", "ocr_2", "ocr_3", "ocr_4", "ocr_5", "ocr_6")
MEDIA_FIELDS = (
    "local_media_path",
    "media_path",
    "video_path",
    "image_path",
    "allas_object",
    "allas_ref",
    "s3_uri",
    "media_ref",
)
URL_FIELDS = ("source_url", "url", "post_url", "video_url")
POLITICAL_PREANALYSIS_KEYS = {
    "empty_signifiers",
    "floating_signifiers",
    "nodal_points",
    "frontiers",
    "ideology",
    "populism",
    "political_alignment",
    "hegemony",
    "political_demands",
    "sentiment",
}
