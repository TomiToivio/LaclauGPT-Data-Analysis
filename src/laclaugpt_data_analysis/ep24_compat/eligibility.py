# Adapted from Tomi Toivio / LaclauGPT-Multimodal-Analysis at 5978efc74cf30cd985b4670f133170d2d581c426 (CC0 1.0 Universal).
"""Offline EP24 retry review for historical export rows. Never starts jobs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

#: Execution status. Deliberately finer than the two-state success/failure the orchestrator had.
NOT_RUN = "not_run"
RUNNING = "running"
SUCCEEDED = "succeeded"
PARTIAL = "partial"
FAILED = "failed"
SKIPPED = "skipped"

#: Values that mean "a later stage may consume this", most permissive first.
USABLE_STATUSES = frozenset({SUCCEEDED, PARTIAL})

#: Fields that, when non-empty, prove a stage produced something a downstream consumer can read.
OUTPUT_FIELDS: dict[int, tuple[str, ...]] = {
    1: ("asr_transcript", "ocr_1", "frame_file"),
    2: ("frame_analysis_1", "frame_quality_status"),
    3: (
        "vllm_video_analysis",
        "vllm_structured_output",
        "vllm_video_markdown_analysis",
        "vllm_video_structured_json",
    ),
    4: ("summary_analysis", "summary_summary_md"),
    5: ("postprocess_entities", "postprocess_themes", "postprocess_summary_md"),
    6: ("laclau_structured_json", "laclau_summary_md"),
    7: ("dna_statements_json", "dna_statement_count", "dna_analysis_markdown"),
    8: ("sna_nodes_json", "sna_edges_json"),
    9: ("rdf_ttl_path",),
}

#: Status field per stage, where the pipeline records one.
STATUS_FIELDS: dict[int, str] = {
    1: "preprocess_status",
    2: "frame_analysis_status",
    3: "vllm_structured_status",
    4: "summary_quality_status",
    5: "",
    6: "laclau_status",
    7: "",
    8: "",
    9: "",
}

SUCCESS_WORDS = frozenset(
    {"ok", "done", "success", "succeeded", "complete", "completed", "available", "cached"}
)

#: The minimum a stage needs from its predecessor, expressed as *data*, not as a predecessor status.
#: Absence of one route is not absence of all routes: text-only records can reach discourse without
#: video, and DNA can be extracted from partial discourse.
INPUT_ROUTES: dict[int, tuple[tuple[str, ...], ...]] = {
    1: (("processing_status",),),
    2: (("frame_file", "frame_timestamp_seconds"), ("asr_transcript",)),
    3: (("frame_file", "frame_timestamp_seconds"),),
    4: (("asr_transcript",), ("ocr_1",), ("frame_analysis_1",)),
    5: (("summary_analysis", "summary_summary_md"), ("asr_transcript",)),
    6: (
        ("postprocess_themes",),
        ("postprocess_entities",),
        ("summary_analysis",),
        ("asr_transcript",),
    ),
    7: (
        ("laclau_structured_json",),
        ("laclau_summary_md",),
        ("postprocess_themes",),
        ("asr_transcript",),
    ),
    8: (("dna_statements_json", "dna_statement_count"), ("postprocess_entities",)),
    9: (("dna_statements_json",), ("sna_nodes_json",), ("laclau_structured_json",)),
}


def _text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text in ("[]", "{}", "null", "None") else text


def _status(row: Mapping[str, Any], step: int) -> str:
    if step == 3 and _text(row.get("vllm_video_status")):
        return _text(row.get("vllm_video_status")).lower()
    field = STATUS_FIELDS.get(step) or ""
    return _text(row.get(field)).lower() if field else ""


def output_present(row: Mapping[str, Any], step: int) -> bool:
    """Whether the stage's consumer-facing artifact exists, independent of any status word."""
    fields = OUTPUT_FIELDS.get(step, ())
    return any(_text(row.get(field)) for field in fields)


def usable_input(row: Mapping[str, Any], step: int) -> tuple[bool, str]:
    """Whether the stage has a minimum valid input route, ignoring predecessor status.

    Returns ``(ok, reason)`` where ``reason`` names the route taken or why none exists. Checking data
    rather than status is the whole point: a predecessor marked ``partial`` may still have produced a
    perfectly good transcript.
    """
    routes = INPUT_ROUTES.get(step)
    if not routes:
        return True, "no prerequisite"
    for route in routes:
        if all(_text(row.get(field)) for field in route):
            return True, "input via " + "+".join(route)
    return False, "no usable input (looked for " + " | ".join("+".join(r) for r in routes) + ")"


@dataclass(frozen=True)
class Assessment:
    """One record's verdict for one stage."""

    stage: int
    execution_status: str
    output_available: bool
    diagnostic: str
    retry_eligible: bool
    reason_code: str = ""

    @property
    def usable_by_downstream(self) -> bool:
        """Downstream stages may proceed on this, with the diagnostic attached."""
        return self.output_available


def assess(
    row: Mapping[str, Any],
    step: int,
    *,
    retry_errors: bool = True,
    include_empty: bool = False,
    elided_fields: Iterable[str] = (),
) -> Assessment:
    """Classify one record for one stage.

    * usable output -> recorded status retained, never retryable
    * output relocated outside the index -> unverifiable, never retryable from this snapshot
    * status says success but no output -> partial, retry only on request
    * status says failure with no output -> failed, retryable
    * no output, no status, no usable input -> skipped (recorded, not retried)
    * no output, no status, usable input -> not_run, retryable
    """
    if step not in OUTPUT_FIELDS:
        raise ValueError("Expected historical EP24 step 1–9")
    if _text(row.get("processing_status")).lower() == "delete":
        return Assessment(step, SKIPPED, False, "excluded", False, "deleted")
    has_output = output_present(row, step)
    status = _status(row, step)
    ok_input, input_note = usable_input(row, step)

    if has_output:
        if status and status not in SUCCESS_WORDS:
            execution = {
                "partial": PARTIAL,
                "running": RUNNING,
                "in_progress": RUNNING,
                "skipped": SKIPPED,
                "skip": SKIPPED,
                "pending": NOT_RUN,
                "not_run": NOT_RUN,
            }.get(status, FAILED)
            return Assessment(
                step, execution, True, f"status={status}; output retained", False, "output_present"
            )
        return Assessment(step, SUCCEEDED, True, "", False, "output_present")

    if set(OUTPUT_FIELDS.get(step, ())) & set(elided_fields):
        return Assessment(
            step,
            PARTIAL,
            False,
            f"status={status or 'unknown'}; output relocated outside index; verify source",
            False,
            "unverifiable_output",
        )

    if status in {"running", "in_progress", "skip", "skipped"}:
        state = RUNNING if status in {"running", "in_progress"} else SKIPPED
        return Assessment(step, state, False, state, False, state)

    if status and status not in SUCCESS_WORDS:
        # A recorded failure with no artifact. Retryable, because nothing usable exists.
        return Assessment(
            step, FAILED, False, f"status={status}", retry_errors, "failed_without_output"
        )

    if status and status in SUCCESS_WORDS:
        # The stage claims success but the consumer-facing artifact is missing. Retrying is opt-in:
        # this is also the signature of a genuinely empty result, and rerunning those by default would
        # spend compute to rediscover that nothing was there.
        return Assessment(
            step,
            PARTIAL,
            False,
            "status claims success but no output field is populated",
            include_empty,
            "success_without_output",
        )

    if not ok_input:
        return Assessment(step, SKIPPED, False, input_note, False, "no_usable_input")

    # Nothing recorded, usable input available: never run.
    return Assessment(step, NOT_RUN, False, input_note, True, "not_run")


def select_reprocess(
    rows: Iterable[Mapping[str, Any]],
    steps: Sequence[int],
    *,
    countries: Sequence[str] | None = None,
    include_empty: bool = False,
    retry_errors: bool = True,
    record_id_field: str = "record_id",
    country_field: str = "country",
    elided_by_country: Mapping[str, Iterable[str]] | None = None,
) -> dict[str, Any]:
    """Build the manifest a selective rerun needs: what to run, what to skip, and why.

    Deterministic: sorted by country, record id and stage, so two runs produce the same manifest and a diff is
    meaningful.
    """
    steps = tuple(dict.fromkeys(steps))
    elisions = {c.strip().lower(): set(fields) for c, fields in (elided_by_country or {}).items()}
    wanted_countries = {c.strip().lower() for c in countries} if countries is not None else None
    selected: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for row in rows:
        record_id = _text(row.get(record_id_field))
        if not record_id:
            continue
        country = _text(row.get(country_field)).lower()
        if wanted_countries is not None and country not in wanted_countries:
            continue
        for step in steps:
            verdict = assess(
                row,
                step,
                retry_errors=retry_errors,
                include_empty=include_empty,
                elided_fields=elisions.get(country, ()),
            )
            entry = {
                "record_id": record_id,
                "country": country,
                "stage": step,
                "reason_code": verdict.reason_code,
                "execution_status": verdict.execution_status,
                "output_available": verdict.output_available,
                "retry_eligible": verdict.retry_eligible,
            }
            if verdict.retry_eligible:
                selected.append(entry)
            else:
                skipped.append(entry)
    selected.sort(key=lambda item: (item["country"], item["record_id"], item["stage"]))
    skipped.sort(key=lambda item: (item["country"], item["record_id"], item["stage"]))
    return {
        "selected": selected,
        "skipped": skipped,
        "counts": {
            "selected": len(selected),
            "skipped": len(skipped),
            "by_stage": {
                str(step): sum(1 for e in selected if e["stage"] == step) for step in steps
            },
            "by_reason": _count_reasons(selected),
        },
    }


def _count_reasons(entries: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["reason_code"]] = counts.get(entry["reason_code"], 0) + 1
    return dict(sorted(counts.items()))


def summary_line(manifest: Mapping[str, Any]) -> str:
    """One-line summary for logs and job output."""
    counts = manifest.get("counts", {})
    stages = ", ".join(f"{k}:{v}" for k, v in (counts.get("by_stage") or {}).items())
    return (
        f"selected {counts.get('selected', 0)} record-stage pairs, "
        f"skipped {counts.get('skipped', 0)} ({stages or 'no stages'})"
    )
