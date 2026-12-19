"""Read-only evidence windows for a single historical record.

Adapted from Tomi Toivio / LaclauGPT, CC0 1.0, Multimodal-Analysis
5978efc74cf30cd985b4670f133170d2d581c426, roihu_postprocess.py
(_prompt_context) and tests/test_step5_evidence_packet.py.
"""

from collections.abc import Mapping

from ..modality_windows import TextWindow, bounded_text


def evidence_windows(record: Mapping[str, object], *, cap_tokens: int) -> dict[str, TextWindow]:
    """Share one estimated text budget across speech, visible text and prior summary.

    Each window retains offsets into its own field. Keep the model summary
    separate and last so it cannot displace primary observations. Never
    stringify arbitrary metadata or include context from neighbouring records.
    """
    remaining = cap_tokens
    windows = {}
    for field in ("asr_transcript", "ocr_1", "summary_analysis"):
        value = record.get(field)
        text = value if isinstance(value, str) and value.strip().lower() != "nan" else ""
        window = bounded_text(text, cap_tokens=remaining)
        windows[field] = window
        remaining -= window.selected_tokens
    return windows
