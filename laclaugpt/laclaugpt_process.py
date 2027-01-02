"""Simple CLI orchestrator for the Phase 0 MongoDB RSS/text pipeline."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from typing import Any

from laclaugpt_discourse import DiscourseParseError, analyze_discourse
from laclaugpt_mongo import find_documents, record_stage_failure, update_document
from laclaugpt_ontology import export_discourse
from laclaugpt_postprocess import validate_summary
from laclaugpt_preprocess import preprocess_record
from laclaugpt_summary import SummaryParseError, summarize_record

STAGES = ("preprocess", "summary", "postprocess", "discourse")


def _status(status: str, error: str | None = None) -> dict[str, Any]:
    value: dict[str, Any] = {"status": status, "updated_at": datetime.now(timezone.utc).isoformat()}
    if error:
        value["error"] = error
    return value


def run_document(
    source: dict[str, Any], stage: str = "all", dry_run: bool = False, project_id: str | None = None
) -> None:
    working = dict(source)

    if stage in ("all", "preprocess"):
        try:
            processed = preprocess_record(working)
            working.update(processed)
            if not dry_run:
                update_document(
                    source,
                    {
                        "document_id": processed["document_id"],
                        "normalized_text": processed["normalized_text"],
                        "content_hash": processed["content_hash"],
                        "metadata": processed["metadata"],
                        "phase0.preprocess": processed["phase0"]["preprocess"],
                    },
                    project_id=project_id,
                )
        except Exception as exc:
            if not dry_run:
                record_stage_failure(source, "preprocess", str(exc), project_id=project_id)
            return

    if not working.get("normalized_text"):
        existing = source.get("normalized_text")
        if existing:
            working["normalized_text"] = existing
            working["document_id"] = source.get("document_id")
            working["metadata"] = source.get("metadata") or {}
        else:
            return

    summary_data = source.get("phase0_summary")
    if stage in ("all", "summary"):
        raw: str | None = None
        try:
            raw, summary_data = summarize_record(working, working["normalized_text"])
            if not dry_run:
                update_document(
                    source,
                    {
                        "phase0_summary_raw": raw,
                        "phase0_summary": summary_data,
                        "phase0.summary": _status("ok"),
                    },
                    project_id=project_id,
                )
        except SummaryParseError as exc:
            if not dry_run:
                record_stage_failure(
                    source,
                    "summary",
                    str(exc),
                    extra_fields={
                        "phase0_summary_raw": exc.raw_response,
                        "phase0_summary_error_metadata": exc.metadata,
                    },
                    project_id=project_id,
                )
            return
        except Exception as exc:
            if not dry_run:
                extra = None
                # Keep whatever the model produced so the failure stays debuggable,
                # mirroring the discourse stage's phase0_discourse_raw (#225).
                if raw:
                    extra = {"phase0_summary_raw": raw}
                else:
                    candidate = getattr(exc, "raw_response", None)
                    if candidate:
                        extra = {"phase0_summary_raw": candidate}
                record_stage_failure(
                    source, "summary", str(exc), extra_fields=extra, project_id=project_id
                )
            return

    if stage in ("all", "postprocess"):
        try:
            if not summary_data:
                summary_data = source.get("phase0_summary") or {}
            validated = validate_summary(working, summary_data).model_dump()
            if not dry_run:
                update_document(
                    source,
                    {
                        "phase0_summary_validated": validated,
                        "phase0.postprocess": _status("ok"),
                    },
                    project_id=project_id,
                )
        except Exception as exc:
            if not dry_run:
                record_stage_failure(
                    source,
                    "postprocess",
                    str(exc),
                    extra_fields={"phase0_summary_validation_error": str(exc)},
                    project_id=project_id,
                )
            return

    if stage in ("all", "discourse"):
        try:
            if not summary_data:
                summary_data = source.get("phase0_summary") or {}
            raw, discourse = analyze_discourse(working, working["normalized_text"], summary_data)
            if not dry_run:
                ontology = export_discourse(working, discourse)
                update_document(
                    source,
                    {
                        "phase0_discourse_raw": raw,
                        "phase0_discourse": discourse,
                        "phase0_ontology": ontology,
                        "phase0.discourse": _status("ok"),
                    },
                    project_id=project_id,
                )
        except DiscourseParseError as exc:
            if not dry_run:
                record_stage_failure(
                    source,
                    "discourse",
                    str(exc),
                    extra_fields={
                        "phase0_discourse_raw": exc.raw_response,
                        "phase0_discourse_error_metadata": exc.metadata,
                    },
                    project_id=project_id,
                )
        except Exception as exc:
            if not dry_run:
                record_stage_failure(source, "discourse", str(exc), project_id=project_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="LaclauGPT Phase 0 RSS/text processor")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--project", default="ai26")
    parser.add_argument("--document-id")
    parser.add_argument("--stage", choices=(*STAGES, "all"), default="all")
    parser.add_argument("--retry-errors", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    for source in find_documents(
        limit=args.limit,
        document_id=args.document_id,
        retry_errors=args.retry_errors,
        project_id=args.project,
    ):
        run_document(source, stage=args.stage, dry_run=args.dry_run, project_id=args.project)


if __name__ == "__main__":
    main()
