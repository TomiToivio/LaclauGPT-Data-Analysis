"""Stage 5 — postprocess: turn proposals into the canonical analysis record.

Purpose
-------
Take the two model proposals (description + discourse analysis) and write them
into the canonical record's analysis surface as *structured, evidence-linked,
human-reviewable* objects. Nothing new is decided here; this stage is where the
pipeline's outputs become stable enough for export, dashboards and review.

Why it is a separate stage
--------------------------
It is the pipeline's schema boundary. Keeping it distinct means:

* the scientific output contract can be read in one place;
* the stages before it can be re-run without touching stored schema;
* the review semantics (every object `PROVISIONAL`) are applied uniformly rather
  than decided per model call.

Human-review semantics
----------------------
Every object this stage writes is `review_status="PROVISIONAL"`. That is not a
formality: it is the pipeline's statement that a model proposal is not a finding
until a researcher validates it. Objects whose validity depends on the wider
corpus rather than this one item (floating/empty signifiers, formations) are
additionally marked `corpus_validation_required`.

Inputs
------
* `record`, the `summary` proposal and the `discourse` proposal;
* `context` — to resolve which optional capability projections are switched on.

Outputs
-------
The record's `analysis` surface, populated and marked analysed; stage outputs
`postprocess` and `effective_analysis_stages`; research layers ensured. Returns
the record.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from ..canonical import (
    CanonicalRecord,
    DiscourseObject,
    Entity,
    Relation,
    RelationChain,
)
from ..formation_vocabulary import FORMATION_VOCABULARY_VERSION, normalize_formation_label
from ..models import Topic
from ..research_record import ensure_research_layers
from ..social_semiotic import UncertaintyObservation
from .evidence import evidence_ids, locate_quote
from .evidence_gate import abstain_without_source_evidence
from .merge_registry_stage import apply_configured_registry
from .proposals import (
    DiscourseProposal,
    DiscursiveElement,
    DiscursiveRelation,
    SummaryResult,
)
from .shared import (
    PipelineContext,
    append_stage,
    effective_stage_set,
    enabled,
    project_config_sha256,
)


def _summary_uncertainty(summary: SummaryResult) -> list[str]:
    """Flatten the summary's uncertainty notes to plain strings."""
    values = getattr(summary, "uncertainty", [])
    return [
        item.description if isinstance(item, UncertaintyObservation) else str(item)
        for item in values
        if item
    ]


def _objects(
    record: CanonicalRecord, items: list[DiscursiveElement], kind: str
) -> list[DiscourseObject]:
    """Build canonical objects from proposed elements, attaching their evidence.

    Signifiers and formations are flagged `corpus_validation_required`: whether a
    signifier is genuinely floating, or empty, or a formation at all is a claim
    about the wider corpus, not about this item. Marking it here keeps a single
    document from asserting something only the collection can establish.
    """
    corpus_required = kind in {"floating_signifier", "empty_signifier", "formation"}
    results: list[DiscourseObject] = []
    for index, item in enumerate(items, start=1):
        label = item.label
        description = None
        metadata: dict[str, object] = {"corpus_validation_required": corpus_required}
        if kind == "formation":
            label, resolved = normalize_formation_label(item.label)
            metadata.update(
                {
                    "formation_vocabulary_version": FORMATION_VOCABULARY_VERSION,
                    "formation_label_resolved": resolved,
                    "original_formation_label": item.label,
                }
            )
            if not resolved:
                # Preserve novel prose without assigning an invented ideology.
                description = item.label
                metadata["requires_label_review"] = True
        if kind == "demand":
            # #935: the reading may declare whether the demand stayed democratic or
            # entered a chain, whether it was met, and who it was addressed to.
            # Only keys the reading actually supplied are carried: an absent key
            # means "never asked", which is not the same as not_decidable.
            for key in ("scope", "satisfaction", "satisfaction_source", "in_chain", "addressee"):
                value = getattr(item, key, None)
                if value is not None:
                    metadata[key] = value
        results.append(
            DiscourseObject(
                object_id=f"{kind}:{index}",
                label=label,
                kind=kind,
                description=description,
                evidence_ids=evidence_ids(record, item.evidence, f"{kind}:{index}"),
                confidence=item.confidence,
                uncertainty=item.uncertainty,
                review_status="PROVISIONAL",
                metadata=metadata,
            )
        )
    return results


def _relation_chains(
    record: CanonicalRecord,
    relations: list[DiscursiveRelation],
    chain_type: Literal["equivalence", "difference"],
) -> list[RelationChain]:
    """Build equivalence/difference chains, dropping self-relations.

    A relation from an element to itself carries no analytical content, so it is
    skipped rather than stored as a degenerate chain.
    """
    return [
        RelationChain(
            chain_id=f"{chain_type}_chain:{index}",
            chain_type=chain_type,
            member_refs=[item.source, item.target],
            evidence_ids=evidence_ids(record, item.evidence, f"{chain_type}_chain:{index}"),
            review_status="PROVISIONAL",
        )
        for index, item in enumerate(relations, start=1)
        if item.source and item.target and item.source != item.target
    ]


def _relation_list(
    record: CanonicalRecord,
    relations: list[DiscursiveRelation],
    *,
    id_prefix: str,
) -> list[Relation]:
    """Turn proposed relations into canonical relations with evidence.

    The same conversion is used for the per-kind antagonism view and for the combined
    relation list. Keeping one function means the two lists cannot drift in how they attach
    evidence or mark review status.
    """
    return [
        Relation(
            relation_id=f"{id_prefix}:{index}",
            relation_type=item.relation_type,
            source_ref=item.source,
            target_ref=item.target,
            evidence_ids=evidence_ids(record, item.evidence, f"{id_prefix}:{index}"),
            review_status="PROVISIONAL",
        )
        for index, item in enumerate(relations, start=1)
    ]


def _evidence_backed_themes(
    record: CanonicalRecord,
    themes: list[DiscursiveElement],
    reserved_labels: set[str],
) -> list[DiscursiveElement]:
    """Keep distinct themes that point at text a reader can find.

    Themes are descriptive labels, but they must not duplicate a signifier or a
    formation, and at least one proposed quotation must resolve in the source.
    The first proposal wins for each normalized label; later duplicates are
    dropped. ``reserved_labels`` is updated so the caller can use it while
    building the next field.
    """
    selected: list[DiscursiveElement] = []
    for theme in themes:
        label = theme.label.strip().casefold()
        if not label or label in reserved_labels:
            continue
        quotes = [
            quote
            for quote in theme.evidence
            if locate_quote(record.content.text or "", quote.strip())[0] is not None
        ]
        if quotes:
            selected.append(theme.model_copy(update={"evidence": quotes}))
            reserved_labels.add(label)
    return selected


def _project_summary_capabilities(
    record: CanonicalRecord, summary: SummaryResult, context: PipelineContext
) -> None:
    """Project the descriptive pass onto the optional summary capabilities.

    Entities, topics and sentiment are separate capabilities a project may switch
    on. When on, they are projected from the *description* rather than re-derived,
    so the same text cannot yield two different topic sets.
    """
    if enabled(context, "entities"):
        record.analysis.entities = [
            Entity(entity_id=f"summary-entity:{i}", label=label, review_status="PROVISIONAL")
            for i, label in enumerate(summary.entities, start=1)
        ]
    if enabled(context, "topics"):
        record.analysis.topics = [
            Topic(
                topic_id=f"summary-topic:{i}",
                canonical_label=label,
                metadata={"source_stage": "summary", "review_status": "PROVISIONAL"},
            )
            for i, label in enumerate(summary.topics, start=1)
        ]
    if enabled(context, "sentiment"):
        record.analysis.sentiments = [
            DiscourseObject(
                object_id=f"summary-sentiment:{i}",
                label=label,
                kind="sentiment",
                review_status="PROVISIONAL",
                metadata={"source_stage": "summary"},
            )
            for i, label in enumerate(summary.sentiment_observations, start=1)
        ]


def _reserved_theme_labels(record: CanonicalRecord, discourse: DiscourseProposal) -> set[str]:
    """Labels that a proposed theme must not repeat.

    A theme is a descriptive label, not a second copy of a signifier or a
    formation. We reserve both the canonical objects already written to the
    record and the raw formation proposals: a formation label may have been
    normalised (or left unresolved) between proposal and storage, and either
    spelling should still prevent a duplicate theme.

    Labels are compared case-insensitively after trimming, because the model
    often varies capitalisation between two references to the same phrase.
    """
    labels = [
        *record.analysis.signifiers,
        *record.analysis.formations,
        *discourse.formation_candidates,
    ]
    return {item.label.strip().casefold() for item in labels if item.label.strip()}


def _merged_uncertainty(summary: SummaryResult, discourse: DiscourseProposal) -> list[str]:
    """Combine both stages' uncertainty notes without duplicates.

    The descriptive stage and the theory stage can notice the same limitation.
    Keeping one copy preserves the evidence without making the record look as if
    two independent checks agreed. Insertion order is retained so a reader can
    still see which stage raised the note first.
    """
    return list(dict.fromkeys(_summary_uncertainty(summary) + discourse.uncertainty))


def postprocess_record(
    record: CanonicalRecord,
    summary: SummaryResult,
    discourse: DiscourseProposal,
    context: PipelineContext | None = None,
) -> CanonicalRecord:
    """Write both proposals into the canonical analysis record."""
    from ..tiktok_pilot import check_record

    check_record(record)
    ctx = context or PipelineContext()

    # Evidence-first: a record with nothing to read is abstained, not interpreted.
    # This covers every caller of the postprocessor, so a caller that skipped the
    # runner-level gate cannot still write labels derived from metadata (#451).
    if abstain_without_source_evidence(record, stage="postprocess"):
        record.analysis.themes = []
        return ensure_research_layers(record)

    record.analysis.status = "analyzed"
    record.analysis.summary = summary.summary or None
    _project_summary_capabilities(record, summary, ctx)

    # Signifiers: floating and empty candidates are stored separately, then
    # combined, so a reviewer can tell which kind the model proposed.
    record.analysis.floating_signifiers = _objects(
        record, discourse.floating_signifier_candidates, "floating_signifier"
    )
    record.analysis.empty_signifier_candidates = _objects(
        record, discourse.empty_signifier_candidates, "empty_signifier"
    )
    record.analysis.signifiers = list(record.analysis.floating_signifiers) + list(
        record.analysis.empty_signifier_candidates
    )
    record.analysis.nodal_points = _objects(record, discourse.nodal_point_candidates, "nodal_point")
    record.analysis.formations = _objects(record, discourse.formation_candidates, "formation")
    # Demands are read by the discourse stage and were dropped here until #918. They stay a plain
    # list of objects: no `kind` (democratic/popular) and no satisfaction, because no stage
    # produces either, and an always-empty metadata key is worse than an absent one.
    record.analysis.demands = _objects(record, discourse.demands, "demand")
    # Themes must be distinct from signifiers/formations and grounded in source
    # text. Keep the first evidence-backed proposal for each normalized label.
    reserved_labels = _reserved_theme_labels(record, discourse)
    themes = _evidence_backed_themes(record, discourse.themes, reserved_labels)
    record.analysis.themes = _objects(record, themes, "theme")
    record.analysis.imaginaries = (
        _objects(record, discourse.imaginary_candidates, "imaginary")
        if enabled(ctx, "sociotechnical_imaginaries")
        else []
    )
    record.analysis.collective_subjects = _objects(
        record, discourse.collective_subjects, "collective_subject"
    )
    record.analysis.frontier = _objects(record, discourse.frontiers, "frontier")
    record.analysis.affects = _objects(record, discourse.affects, "affect")
    record.analysis.formula_of_populism = {
        "populist": discourse.populist,
        "non_populist_reason": discourse.non_populist_reason,
        **discourse.formula_of_populism,
    }
    record.analysis.uncertainty = _merged_uncertainty(summary, discourse)
    record.analysis.abstentions = discourse.abstentions
    record.analysis.equivalence_chains = _relation_chains(
        record, discourse.equivalences, "equivalence"
    )
    record.analysis.difference_chains = _relation_chains(
        record, discourse.differences, "difference"
    )
    record.analysis.antagonisms = _relation_list(
        record, discourse.antagonisms, id_prefix="antagonism"
    )

    # The combined relation list keeps every relation kind together for export and
    # graphing; the per-kind lists above remain the authoritative typed views.
    relations = (
        discourse.articulations
        + discourse.equivalences
        + discourse.differences
        + discourse.antagonisms
    )
    record.analysis.relations = _relation_list(record, relations, id_prefix="relation")

    append_stage(
        record,
        "postprocess",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "schema": "canonical-analysis-v1",
            "validated": True,
            "source_stages": ["summary", "discourse"],
            "topics": [item.canonical_label for item in record.analysis.topics],
            "entities": [item.label for item in record.analysis.entities],
            "sentiments": [item.label for item in record.analysis.sentiments],
            "uncertainty": record.analysis.uncertainty,
        },
    )
    # Record which optional stages were actually in force for this run, so the
    # result does not have to be interpreted by guessing from its shape.
    append_stage(
        record,
        "effective_analysis_stages",
        {
            "stages": effective_stage_set(ctx),
            "project_config_revision": ctx.project_config_revision,
            "project_config_sha256": project_config_sha256(ctx),
        },
    )
    record.analysis.completed_at = datetime.now(UTC)
    # Labels exist now; the pinned merge registry decides what they are called (#311). Off unless
    # LACLAUGPT_MERGE_REGISTRY is set; a registry that is set but untrustworthy raises here, because an
    # output that says "canonicalised" and carries raw labels is worse than a failed run.
    apply_configured_registry(record)

    return ensure_research_layers(record)
