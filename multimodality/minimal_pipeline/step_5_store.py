"""Step 5 of the minimal Multimodality stage: structured output, normalisation, storage (#905).

Three jobs, in this order, and none of them adds analysis:

1. **Structured output.** Take the fenced JSON record Step 4 ended with, validate it
   against the schema, and — only when it is missing or invalid — ask the model once to
   convert the analysis. A validation failure is reported with the field that failed;
   a record is never silently repaired into validity.
2. **Entity normalisation.** Group the actor labels that are spellings of one another
   (case, spacing, punctuation, a typo) and record every merge, as described in
   ``normalize.py``. Party aliases stay a codebook decision.
3. **Storage.** Write the record through the module's existing store — MongoDB when it is
   reachable, SQLite always, CSV alongside — under the step name ``minimal``.

The readable analysis is stored verbatim next to the record, so a consumer can always
check the JSON against the prose it was made from.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from multimodality.minimal_pipeline import normalize, providers, shared
from multimodality.minimal_pipeline import record as record_module

STEP_NAME = "minimal"
STORE_PROMPT_FILE = "05_structured_output.md"
MAX_REPAIRS = 2


def _schema_text() -> str:
    return json.dumps(record_module.json_schema(), ensure_ascii=False)


def _parse_answer(text: str) -> dict:
    """Read a JSON object from a model answer that may still carry a fence or a preamble."""
    body = record_module.extract_json_block(text) or text.strip()
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the model answer")
    data = json.loads(body[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("the model answer is not a JSON object")
    return data


def _repair(
    markdown: str,
    error: str,
    config: providers.ProviderConfig,
    *,
    complete=providers.complete,
) -> dict:
    """One bounded conversion attempt: the analysis in, the record out."""
    system = shared.load_prompt(STORE_PROMPT_FILE)
    user = (
        "SCHEMA (authoritative; additional properties are forbidden)\n"
        f"{_schema_text()}\n\n"
        "ANALYSIS TO CONVERT\n"
        f"{markdown}\n\n"
        f"WHY THE PREVIOUS ATTEMPT FAILED\n{error}\n\n"
        "TASK\nReturn one JSON object that validates against the schema and adds no analysis."
    )
    answer, _ = complete(config, system=system, user=user, model=config.text_model)
    return _parse_answer(answer)


def to_record(
    markdown: str,
    payload: dict[str, Any],
    analysis_meta: dict[str, Any],
    config: providers.ProviderConfig,
    *,
    complete=providers.complete,
    max_repairs: int = MAX_REPAIRS,
) -> tuple[record_module.MinimalRecord, dict[str, Any]]:
    """Validate the analysis's structured record, converting it when necessary."""
    source = payload.get("source") or {}
    keyframe = payload.get("keyframe") or {}
    attempts: list[str] = []

    candidate: dict | None = None
    block = record_module.extract_json_block(markdown)
    if block:
        try:
            candidate = _parse_answer(block)
            error = ""
        except ValueError as exc:
            error = f"the fenced block is not a JSON object: {exc}"
    else:
        error = "the analysis contains no fenced ```json block"

    parsed: record_module.MinimalRecord | None = None
    repairs = 0
    while True:
        if candidate is not None:
            try:
                parsed = record_module.parse_record(candidate)
                break
            except (ValidationError, ValueError) as exc:
                error = f"schema validation failed: {exc}"
                candidate = None
        if repairs >= max_repairs:
            raise ValueError("structured output failed: " + (error or "no usable record"))
        repairs += 1
        attempts.append(error)
        try:
            candidate = _repair(markdown, error, config, complete=complete)
        except (ValueError, json.JSONDecodeError) as exc:
            error = f"the conversion returned no JSON object: {exc}"
            candidate = None

    # The model may not rename the artefact or move the keyframe. Identity comes from Step 1.
    parsed.source.source_url = str(source.get("source_url") or parsed.source.source_url)
    parsed.source.record_id = str(source.get("record_id") or parsed.source.record_id)
    parsed.source.project_id = str(source.get("project_id") or parsed.source.project_id)
    parsed.source.platform = str(source.get("platform") or parsed.source.platform)
    parsed.source.captured_at = str(source.get("captured_at") or parsed.source.captured_at)
    parsed.source.language = str(source.get("language") or parsed.source.language)
    parsed.source.media_type = source.get("media_type") or parsed.source.media_type
    parsed.source.duration_s = source.get("duration_s")
    parsed.source.modes_present = list(source.get("modes_present") or [])
    parsed.source.modes_missing = list(source.get("modes_missing") or [])
    parsed.keyframe = record_module.Keyframe(
        requested_at_s=float(keyframe.get("requested_at_s") or 1.0),
        actual_at_s=keyframe.get("actual_at_s"),
        sha256=str(keyframe.get("sha256") or ""),
    )
    parsed.provenance = record_module.Provenance(
        provider=str(analysis_meta.get("provider") or config.name),
        model=str(analysis_meta.get("model") or config.text_model),
        endpoint=str(analysis_meta.get("endpoint") or config.base_url),
        prompt_id=str(analysis_meta.get("prompt_id") or ""),
        prompt_sha256=str(analysis_meta.get("prompt_sha256") or ""),
        schema_version=record_module.SCHEMA_VERSION,
        ontology_version=record_module.ONTOLOGY_VERSION,
        created_at=shared.now_iso(),
    )
    return parsed, {"attempts": attempts, "converted": bool(attempts)}


def normalise_labels(
    parsed: record_module.MinimalRecord, *, known: list[str] | None = None
) -> list[dict]:
    """Apply the deterministic label normalisation in place; return the merges."""
    labels = [actor.label for actor in parsed.analysis.actors]
    canonical, merges = normalize.canonicalize(labels, known=known or [])
    mapping = {merge["raw"]: merge["canonical"] for merge in merges}
    for actor in parsed.analysis.actors:
        actor.label = mapping.get(actor.label, actor.label)
    parsed.entity_resolution = record_module.EntityResolution(
        canonical_labels=canonical, merges=merges
    )
    return merges


def known_labels(path: Path | None = None) -> list[str]:
    """Canonical labels already written by earlier runs, so a rerun keeps them stable."""
    from multimodality.storage import sqlite_path

    target = Path(path or sqlite_path())
    if not target.is_file():
        return []
    labels: list[str] = []
    try:
        connection = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
    except sqlite3.Error:
        return labels
    try:
        rows = connection.execute(
            "SELECT payload_json FROM step_results WHERE step = ?", (STEP_NAME,)
        ).fetchall()
    except sqlite3.Error:
        return labels
    finally:
        connection.close()
    for (payload_json,) in rows:
        try:
            payload = json.loads(payload_json)
        except (TypeError, ValueError):
            continue
        for label in (payload.get("entity_resolution") or {}).get("canonical_labels") or []:
            if isinstance(label, str) and label not in labels:
                labels.append(label)
    return labels


def store(
    parsed: record_module.MinimalRecord,
    markdown: str,
    *,
    enabled: bool = True,
) -> str | None:
    """Write the record and its readable analysis through the module's existing store."""
    if not enabled:
        return None
    from multimodality.storage import save_step_result

    path = save_step_result(
        STEP_NAME,
        parsed.source.source_url,
        parsed.model_dump(),
        markdown,
        csv_row={
            "schema_version": parsed.schema_version,
            "project_id": parsed.source.project_id,
            "media_type": parsed.source.media_type,
            "actors": len(parsed.analysis.actors),
            "signifiers": len(parsed.analysis.signifiers),
            "review_status": parsed.review.status,
        },
    )
    return str(path) if path else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal Step 5: structured output and storage")
    parser.add_argument("--analysis", required=True, help="Step 4 output (analysis + JSON block)")
    parser.add_argument("--payload", required=True, help="Step 1 payload JSON")
    parser.add_argument("--provider", help="ollama_local | vllm | ollama_cloud | qwen_cloud")
    parser.add_argument("--host", help="laskin | noopunk | roihu | localhost")
    parser.add_argument("--model", help="Override the text model")
    parser.add_argument("--output", required=True, help="Where to write the validated record")
    parser.add_argument("--no-store", action="store_true", help="Do not write to MongoDB/SQLite")
    args = parser.parse_args(argv)

    markdown = shared.read_text(args.analysis)
    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    config = providers.resolve(args.provider, host=args.host, text_model=args.model)
    parsed, meta = to_record(markdown, payload, {}, config)
    merges = normalise_labels(parsed, known=known_labels())
    shared.write_json(Path(args.output), parsed.model_dump())
    stored = store(parsed, markdown, enabled=not args.no_store)
    print(
        json.dumps(
            {"record": args.output, "stored": stored, "merges": len(merges), **meta},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
