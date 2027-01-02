"""The per-record stage loop of the EP24 Roihu reprocessing (#1049).

`process` runs one row through the visible stage order — normalize, media,
representations, preanalysis, analysis, phase2, postprocess — caching each stage by its
fingerprint in `EP24State`. Media failure does not abort a row that still has text or
OCR evidence; an error in a model stage is recorded and stops that row.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ..ep24_phase2 import PHASE2_PROMPT_VERSION, code_dna_statements, persist_statements
from ..roihu_common import sha256_text, stable_json
from .analysis import run_discourse, run_preanalysis
from .codebooks import match_codebook
from .constants import OCR_FIELDS, PREANALYSIS_PROMPT_VERSION, PROMPT_VERSION
from .media import (
    derive_frames,
    existing_representations,
    materialize_media,
    maybe_transcribe_audio,
)
from .records import clean, source_text, stable_record_id
from .state import EP24State, StageResult


def _stage_normalize(
    state: EP24State,
    rid: str,
    fp: str,
    normalized: dict[str, Any],
    *,
    source_file: Path,
    rownum: int,
    country: str,
    language: str,
    source_fp: str,
    legacy: dict[str, Any],
) -> None:
    """Stage 'normalize': write the normalized text and the source/legacy evidence once."""
    if state.cached(rid, "normalize", fp) is None:
        state.write(StageResult(rid, "normalize", fp, "ok", normalized))
        state.evidence(
            "source_units",
            rid,
            "row",
            {
                "source_file": source_file.name,
                "row_number": rownum,
                "source_fingerprint": source_fp,
                "country": country,
                "language": language,
            },
            fp,
        )
        state.evidence("legacy_annotations", rid, "legacy", legacy, fp)


def _stage_media(
    state: EP24State,
    rid: str,
    fp: str,
    row: dict[str, Any],
    paths: dict[str, Path],
    config: dict[str, Any],
    text: str,
) -> dict[str, Any] | None:
    """Stage 'media': materialize media; return None when the row has nothing else to stand on."""
    media = state.cached(rid, "media", fp)
    if media is None:
        media = materialize_media(row=row, record_id=rid, paths=paths, config=config)
        status = "error" if media["coverage"] == "failed" else "ok"
        state.write(
            StageResult(
                rid,
                "media",
                fp,
                status,
                media,
                media.get("reason", "") if status == "error" else "",
            )
        )
        state.evidence("media_assets", rid, "primary", media, fp)
        # Media failure does not abort a row if text/legacy derived evidence exists.
        if (
            status == "error"
            and not text
            and not any(clean(row.get(field)) for field in OCR_FIELDS)
        ):
            return None

    return media


def _stage_representations(
    state: EP24State,
    rid: str,
    fp: str,
    row: dict[str, Any],
    media: dict[str, Any],
    paths: dict[str, Path],
    config: dict[str, Any],
) -> dict[str, Any]:
    """Stage 'representations': existing items plus ASR and derived frames, with their evidence."""
    reps = state.cached(rid, "representations", fp)
    if reps is None:
        reps = existing_representations(row, rid)
        asr = maybe_transcribe_audio(media, config)
        if asr.get("text"):
            reps["items"].append(
                {
                    "representation_id": f"{rid}:asr",
                    "type": "asr",
                    "modality": "auditory",
                    "text": asr["text"],
                    "verification": "newly-generated",
                    "segments": asr.get("segments", []),
                }
            )
        frames = derive_frames(media, paths, rid, config)
        reps["frames"] = frames
        reps["asr_coverage"] = asr
        coverage = "processed" if reps["items"] or frames else "not_provided"
        reps["coverage"] = coverage
        state.write(StageResult(rid, "representations", fp, "ok", reps))
        for item in reps["items"]:
            state.evidence("representations", rid, item["representation_id"], item, fp)
            if item["type"] == "asr":
                state.evidence("asr", rid, item["representation_id"], item, fp)
            if item["type"] == "ocr":
                state.evidence("ocr", rid, item["representation_id"], item, fp)
        for frame in frames:
            state.evidence("frames", rid, frame["frame_id"], frame, fp)
        if asr.get("coverage") not in {"processed", "not_provided"}:
            state.evidence("uncertainties", rid, "asr-coverage", asr, fp)

    return reps


def _stage_preanalysis(
    state: EP24State,
    rid: str,
    fp: str,
    *,
    model: str,
    country: str,
    language: str,
    reps: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    """Stage 'preanalysis': the social-semiotic pre-analysis; None when the model call fails."""
    preanalysis = state.cached(rid, "preanalysis", fp)
    if preanalysis is None:
        try:
            preanalysis = run_preanalysis(
                model=model,
                record_id=rid,
                country=country,
                language=language,
                representations=reps,
                frames=reps.get("frames", []),
                config=config,
            )
            state.write(StageResult(rid, "preanalysis", fp, "ok", preanalysis))
            state.evidence(
                "social_semiotic_preanalysis", rid, PREANALYSIS_PROMPT_VERSION, preanalysis, fp
            )
            for index, relation in enumerate(preanalysis["parsed"].get("intermodal_relations", [])):
                state.evidence("relations", rid, f"intermodal-{index}", relation, fp)
            for index, uncertainty in enumerate(preanalysis["parsed"].get("uncertainty", [])):
                state.evidence("uncertainties", rid, f"preanalysis-{index}", uncertainty, fp)
        except Exception as exc:
            state.write(StageResult(rid, "preanalysis", fp, "error", {}, str(exc)))
            return None

    return preanalysis


def _stage_analysis(
    state: EP24State,
    rid: str,
    fp: str,
    *,
    model: str,
    country: str,
    preanalysis: dict[str, Any],
    matches: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    """Stage 'analysis': the discourse analysis; None when the model call fails."""
    analysis = state.cached(rid, "analysis", fp)
    if analysis is None:
        try:
            analysis = run_discourse(
                model=model,
                country=country,
                preanalysis=preanalysis,
                matches=matches,
                config=config,
            )
            state.write(StageResult(rid, "analysis", fp, "ok", analysis))
            state.evidence("discourse_analysis", rid, PROMPT_VERSION, analysis, fp)
        except Exception as exc:
            state.write(StageResult(rid, "analysis", fp, "error", {}, str(exc)))
            return None

    return analysis


def _stage_phase2(
    state: EP24State,
    rid: str,
    fp: str,
    *,
    model: str,
    country: str,
    language: str,
    row: dict[str, Any],
    preanalysis: dict[str, Any],
    analysis: dict[str, Any],
    matches: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    """Stage 'phase2': code the DNA statements and persist them; None on failure."""
    phase2 = state.cached(rid, "phase2", fp)
    if phase2 is None:
        try:
            statements = code_dna_statements(
                record_id=rid,
                country=country,
                language=language,
                row=row,
                preanalysis=preanalysis,
                analysis=analysis,
                matches=matches,
                model=model,
                config=config,
            )
            persist_statements(state.path, rid, statements, fp, time.time())
            phase2 = {
                "prompt_version": PHASE2_PROMPT_VERSION,
                "statement_count": len(statements),
                "statement_ids": [item["statement_id"] for item in statements],
                "stage_order": ["phase1_preanalysis", "phase1_laclau", "dna", "sna", "rdf"],
            }
            state.write(StageResult(rid, "phase2", fp, "ok", phase2))
        except Exception as exc:
            state.write(StageResult(rid, "phase2", fp, "error", {}, str(exc)))
            return None

    return phase2


def _stage_postprocess(
    state: EP24State,
    rid: str,
    fp: str,
    *,
    legacy: dict[str, Any],
    analysis: dict[str, Any],
    matches: list[dict[str, Any]],
    media: dict[str, Any],
    reps: dict[str, Any],
    preanalysis: dict[str, Any],
) -> None:
    """Stage 'postprocess': join legacy annotations, new labels, matches and coverage."""
    if state.cached(rid, "postprocess", fp) is None:
        post = {
            "legacy": legacy,
            "new_entities": analysis["parsed"].get("entities", []),
            "new_themes": analysis["parsed"].get("themes", []),
            "codebook_matches": matches,
            "multimodal_coverage": {
                "media": media.get("coverage", "not_provided"),
                "asr": reps.get("asr_coverage", {}).get("coverage", "not_provided"),
                "frames": "processed" if reps.get("frames") else "not_provided",
            },
            "phase1_preanalysis_schema": preanalysis["parsed"].get("schema_version"),
        }
        state.write(StageResult(rid, "postprocess", fp, "ok", post))
        state.evidence("postprocess", rid, "canonical", post, fp)


def process(
    country: str,
    row: dict[str, Any],
    source_file: Path,
    state: EP24State,
    entries: list[dict[str, Any]],
    model: str,
    book_hash: str,
    config_hash: str,
    config: dict[str, Any],
    paths: dict[str, Path],
) -> None:
    rownum = int(row["ep24_input_row"])
    rid = stable_record_id(row, country=country, source_name=source_file.name, row_number=rownum)
    text = source_text(row)
    source_fp = sha256_text(stable_json(row))
    legacy = {
        "entities": [
            clean(row.get(key))
            for key in ("entities", "spacy_entities", "new_entity")
            if clean(row.get(key))
        ],
        "themes": [
            clean(row.get(key))
            for key in ("topics", "political_themes", "new_theme")
            if clean(row.get(key))
        ],
    }
    legacy_fp = sha256_text(stable_json(legacy))
    language = clean(row.get("whisper_language")) or ("fi" if country == "FI" else "pl")
    state.upsert(rid, country, language, source_file.name, rownum, source_fp, legacy_fp, row)
    fp = sha256_text(
        stable_json(
            {
                "source": source_fp,
                "model": model,
                "prompt": PROMPT_VERSION,
                "codebook": book_hash,
                "config": config_hash,
            }
        )
    )

    normalized = {"text": text, "language": language, "country": country}

    _stage_normalize(
        state,
        rid,
        fp,
        normalized,
        source_file=source_file,
        rownum=rownum,
        country=country,
        language=language,
        source_fp=source_fp,
        legacy=legacy,
    )
    media = _stage_media(state, rid, fp, row, paths, config, text)
    if media is None:
        return
    reps = _stage_representations(state, rid, fp, row, media, paths, config)
    matches = match_codebook(
        "\n".join([item.get("text", "") for item in reps["items"]]), entries, country=country
    )
    preanalysis = _stage_preanalysis(
        state, rid, fp, model=model, country=country, language=language, reps=reps, config=config
    )
    if preanalysis is None:
        return
    analysis = _stage_analysis(
        state,
        rid,
        fp,
        model=model,
        country=country,
        preanalysis=preanalysis,
        matches=matches,
        config=config,
    )
    if analysis is None:
        return
    phase2 = _stage_phase2(
        state,
        rid,
        fp,
        model=model,
        country=country,
        language=language,
        row=row,
        preanalysis=preanalysis,
        analysis=analysis,
        matches=matches,
        config=config,
    )
    if phase2 is None:
        return
    _stage_postprocess(
        state,
        rid,
        fp,
        legacy=legacy,
        analysis=analysis,
        matches=matches,
        media=media,
        reps=reps,
        preanalysis=preanalysis,
    )
