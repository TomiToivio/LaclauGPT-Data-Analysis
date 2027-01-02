"""The two model calls of the EP24 Roihu runner (#1049).

`run_preanalysis` builds the Phase 1 evidence bundle for a record and validates the
model response against the social-semiotic boundary and the proposal model;
`run_discourse` guards against cloud fallback and non-local Ollama, sends the validated
pre-analysis plus codebook matches, and normalises the analysis lists.
"""

from __future__ import annotations

import os
from typing import Any

from ..hungary26_roihu import ollama_chat
from ..roihu_common import stable_json
from ..social_semiotic import MultimodalSummaryProposal, assert_preanalysis_boundary
from .constants import PREANALYSIS_PROMPT_VERSION
from .prompts import ANALYSIS_KEYS, DISCOURSE_SYSTEM, PREANALYSIS_SYSTEM, parse_object


def run_preanalysis(
    *,
    model: str,
    record_id: str,
    country: str,
    language: str,
    representations: dict[str, Any],
    frames: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any]:
    evidence: list[dict[str, Any]] = []
    for item in representations["items"]:
        modality = item["modality"]
        if modality not in {"linguistic", "visual", "auditory", "typographic", "metadata"}:
            modality = "other"
        evidence.append(
            {
                "evidence_id": item["representation_id"],
                "modality": modality,
                "source_ref": item["type"],
                "exact_text": item.get("text", ""),
                "confidence": "medium"
                if item.get("verification", "").startswith("legacy")
                else "high",
                "uncertainty": item.get("verification", ""),
            }
        )
    frame_refs = []
    for frame in frames:
        eid = f"{record_id}:frame:{frame['frame_id']}"
        evidence.append(
            {
                "evidence_id": eid,
                "modality": "visual",
                "source_ref": frame["path"],
                "frame_id": frame["frame_id"],
                "timestamp_start": frame.get("timestamp_seconds", 0.0),
                "confidence": "high",
            }
        )
        frame_refs.append({**frame, "evidence_id": eid})
    missing = []
    present = sorted({item["modality"] for item in evidence})
    if "visual" not in present:
        missing.append("visual")
    if "auditory" not in present:
        missing.append("auditory")
    skeleton = {
        "schema_version": "social-semiotic-preanalysis.v1",
        "prompt_version": PREANALYSIS_PROMPT_VERSION,
        "source_languages": [language] if language else [],
        "modalities_present": present,
        "modalities_missing": missing,
        "evidence": evidence,
    }
    prompt = stable_json(
        {
            "record_id": record_id,
            "country": country,
            "required_schema_seed": skeleton,
            "representations": representations["items"],
            "frames": [{k: v for k, v in frame.items() if k != "path"} for frame in frame_refs],
        }
    )
    images = [frame["path"] for frame in frame_refs]
    raw = ollama_chat(
        model=model,
        system=PREANALYSIS_SYSTEM,
        user=prompt,
        images=images,
        num_ctx=int(config.get("num_ctx", 32768)),
        num_predict=int(config.get("preanalysis_num_predict", 3072)),
    )
    parsed = parse_object(raw)
    # Ensure the immutable evidence bundle survives even if the model omits it.
    parsed.setdefault("schema_version", "social-semiotic-preanalysis.v1")
    parsed.setdefault("prompt_version", PREANALYSIS_PROMPT_VERSION)
    parsed.setdefault("source_languages", skeleton["source_languages"])
    parsed.setdefault("modalities_present", skeleton["modalities_present"])
    parsed.setdefault("modalities_missing", skeleton["modalities_missing"])
    parsed.setdefault("evidence", skeleton["evidence"])
    assert_preanalysis_boundary(parsed)
    proposal = MultimodalSummaryProposal.model_validate(parsed)
    return {"raw": raw, "parsed": proposal.model_dump(mode="json")}


def run_discourse(
    *,
    model: str,
    country: str,
    preanalysis: dict[str, Any],
    matches: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any]:
    if os.getenv("LLM_ALLOW_CLOUD_FALLBACK", "0") not in {"0", "false", "False", ""}:
        raise ValueError("cloud fallback forbidden")
    host = os.getenv("OLLAMA_HOST", "")
    if host and "127.0.0.1" not in host and "localhost" not in host:
        raise ValueError("localhost Ollama required")
    raw = ollama_chat(
        model=model,
        system=DISCOURSE_SYSTEM,
        user=stable_json(
            {
                "country": country,
                "phase1_social_semiotic_preanalysis": preanalysis["parsed"],
                "researcher_grounded_codebook_matches": matches,
            }
        ),
        num_ctx=int(config.get("num_ctx", 32768)),
        num_predict=int(config.get("num_predict", 3072)),
    )
    payload = parse_object(raw)
    for key in ANALYSIS_KEYS:
        value = payload.get(key, [])
        payload[key] = value if isinstance(value, list) else ([] if value is None else [value])
    return {"raw": raw, "parsed": payload}
