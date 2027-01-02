"""Turn stored DNA statement coding results into evidence-bearing DiscourseStatement inputs."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from ..interoperability import DiscourseStatement, Producer
from .inputs import (
    _STANCE_UNKNOWN,
    StoredStatements,
    _confidence,
    _digest,
    _mapping,
    _review_status,
    _rows,
    _text,
    _timestamp,
)


def _coding(document: Mapping[str, Any]) -> Mapping[str, Any]:
    record = _mapping(document.get("result")) or document
    plugins = _mapping(_mapping(record.get("analysis")).get("plugin_results"))
    return _mapping(plugins.get("dna_statement_coding"))


def _statement(
    raw: Mapping[str, Any], coding: Mapping[str, Any], source_url: str
) -> DiscourseStatement:
    """Validate one stored statement before it can enter a projection.

    A statement that no longer satisfies the contract is refused rather than repaired: coercing it
    would put a guess into the graph. The evidence span and the recorded model/prompt identity are
    what make the projected edge traceable back to a source and a run.
    """
    statement_id = _text(raw.get("statement_id"))
    actor_id = _text(raw.get("actor_id"))
    concept_id = _text(raw.get("concept_id"))
    if not all((statement_id, actor_id, concept_id, source_url)):
        raise ValueError("statement without stable identities or a source")
    if actor_id == concept_id:
        raise ValueError("actor and concept IDs must be distinct")
    evidence = _mapping(raw.get("evidence"))
    quote = _text(evidence.get("quote"))
    if not quote:
        raise ValueError("statement without a verbatim evidence quote")
    prompt_version = (
        _text(raw.get("prompt_version")) or _text(coding.get("prompt_version")) or "unknown"
    )
    model = _text(raw.get("model_version")) or _text(raw.get("coder_id_or_model")) or "unknown"
    metadata = _mapping(raw.get("metadata"))
    return DiscourseStatement(
        statement_id=statement_id,
        actor_id=actor_id,
        actor_label=_text(raw.get("actor_name")) or actor_id,
        concept_id=concept_id,
        concept_label=_text(raw.get("concept_label"))
        or _text(raw.get("proposition"))
        or concept_id,
        qualifier=_text(raw.get("stance")) or _STANCE_UNKNOWN,
        source_url=source_url,
        source_document_id=_text(raw.get("source_record_id")) or source_url,
        evidence_id="evidence:"
        + _digest(source_url, quote, evidence.get("start_char"), evidence.get("end_char")),
        evidence_text=quote,
        timestamp=_timestamp(raw.get("timestamp")),
        document_attributes={
            "platform": _text(raw.get("platform")),
            "coder_type": _text(raw.get("coder_type")),
            "validation_status": _text(raw.get("validation_status")),
            "abstained": raw.get("abstained") is True,
            **(
                {
                    "attribution": metadata.get("attribution"),
                    "language": raw.get("language"),
                    "evidence_span": dict(evidence),
                }
                if metadata.get("parliamentary_speech")
                else {}
            ),
        },
        producer=Producer(type="model", id=model, version=prompt_version),
        confidence=_confidence(raw.get("confidence")),
        uncertainty=_text(metadata.get("notes")) or None,
        provenance_id="prov:" + _digest(source_url, statement_id, prompt_version, model),
        review_status=_review_status(_text(raw.get("validation_status"))),
    )


def statements_from_results(documents: Iterable[Mapping[str, Any]]) -> StoredStatements:
    """Project stored DNA coding proposals into the publication contract.

    Documents are expected in a stable order (the caller sorts by ``created_at``), because a
    re-analysed source repeats the same statement ID with differently worded text: the first one
    wins and the repetition is counted, so one identity never enters the graph twice.
    """
    stored = StoredStatements()
    by_id: set[str] = set()
    pending: list[tuple[DiscourseStatement, Mapping[str, Any]]] = []
    from ..parliamentary_speech import eligible_statement, is_parliamentary_speech

    rows = list(documents)
    latest_speech: dict[str, int] = {}
    for index, document in enumerate(rows):
        result = _mapping(document.get("result")) or document
        if is_parliamentary_speech(_mapping(result.get("source"))):
            latest_speech[_text(result.get("source_url"))] = index
    for index, document in enumerate(rows):
        result = _mapping(document.get("result")) or document
        if (
            is_parliamentary_speech(_mapping(result.get("source")))
            and latest_speech.get(_text(result.get("source_url"))) != index
        ):
            continue
        run_id = _text(document.get("run_id")) or _text(result.get("run_id"))
        if run_id:
            stored.run_ids[run_id] += 1
        coding = _coding(document)
        fallback_source = _text(result.get("source_url")) or _text(document.get("source_url"))
        for raw in _rows(_mapping(coding.get("proposal")).get("statements")):
            if not eligible_statement(result, _mapping(raw)):
                stored.invalid += 1
                continue
            try:
                statement = _statement(
                    _mapping(raw), coding, _text(raw.get("source_url")) or fallback_source
                )
            except ValueError:
                stored.invalid += 1
                continue
            if statement.statement_id in by_id:
                stored.duplicates += 1
                continue
            by_id.add(statement.statement_id)
            pending.append((statement, _mapping(raw)))
    # One identity may not play two roles in the same graph. Where the coder used the same slug as
    # both an actor and a concept, every statement touching it is refused and named, instead of
    # silently re-labelling one side.
    ambiguous = {statement.actor_id for statement, _ in pending} & {
        statement.concept_id for statement, _ in pending
    }
    for statement, raw in pending:
        if statement.actor_id in ambiguous or statement.concept_id in ambiguous:
            stored.conflicted.append(statement.statement_id)
            continue
        stored.statements.append(statement)
        stored.stance[statement.qualifier or _STANCE_UNKNOWN] += 1
        stored.validation[_text(raw.get("validation_status")) or "unknown"] += 1
        stored.prompt_versions[_text(raw.get("prompt_version")) or "unknown"] += 1
    if stored.conflicted:
        stored.notes.append(
            f"{len(stored.conflicted)} statement(s) refused because the coder used the same identity "
            f"as both actor and concept ({', '.join(sorted(ambiguous))}); the coding has to "
            "distinguish them before those statements can be projected."
        )
    if stored.duplicates:
        stored.notes.append(
            f"{stored.duplicates} repeated statement ID(s) across re-analysed sources; "
            "the first coded instance was kept."
        )
    if stored.invalid:
        stored.notes.append(
            f"{stored.invalid} stored statement(s) no longer satisfy the contract and were refused."
        )
    if stored.stance.get(_STANCE_UNKNOWN):
        stored.notes.append(
            f"{stored.stance[_STANCE_UNKNOWN]} statement(s) carry no recorded stance; they are "
            "published with qualifier 'unknown' rather than assigned a position."
        )
    return stored
