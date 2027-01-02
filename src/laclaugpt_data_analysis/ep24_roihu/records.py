"""Row and record identities for the EP24 Roihu runner (#1049).

`clean` normalises one cell, `source_text` composes the source-language text block from
the text fields, and `stable_record_id` derives the stable EP24 record id (preferring the
row's own identity fields over a row-position hash).
"""

from __future__ import annotations

from typing import Any

from ..roihu_common import sha256_text, stable_json
from .constants import TEXT_FIELDS


def clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.casefold() in {"nan", "none", "null"} else text


def source_text(row: dict[str, Any]) -> str:
    chunks: list[str] = []
    seen: set[str] = set()
    for field in TEXT_FIELDS:
        value = clean(row.get(field))
        if value and value not in seen:
            chunks.append(f"[{field}] {value}")
            seen.add(value)
    return "\n".join(chunks)


def stable_record_id(
    row: dict[str, Any], *, country: str, source_name: str, row_number: int
) -> str:
    for field in ("new_id", "video_id", "old_id", "source_url", "source_recording"):
        value = clean(row.get(field))
        if value:
            token = sha256_text(country + "|" + field + "|" + value)[:20]
            return f"ep24-{country.lower()}-{token}"
    payload = stable_json(
        {"country": country, "source": source_name, "row": row_number, "data": row}
    )
    return f"ep24-{country.lower()}-{sha256_text(payload)[:20]}"
