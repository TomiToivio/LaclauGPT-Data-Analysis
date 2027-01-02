"""Materialize a canonical record into an RDF dataset (stable URIs, provenance, language tags)."""

from __future__ import annotations

import hashlib
import urllib.parse
import urllib.request
from typing import Any

from ..canonical import CanonicalRecord
from .config import (
    DCTERMS,
    DEFAULT_RESOURCE_BASE,
    LACLAUGPT,
    OA,
    PROV,
    RDF_PROFILE_VERSION,
    SCHEMA,
    SKOS,
    _require_rdflib,
)


def _project_id(project_config: dict[str, Any] | None, fallback: str = "generic") -> str:
    root = project_config or {}
    value = root.get("project_id") or root.get("project") or root.get("id") or fallback
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(value).strip())
    return safe.strip("-") or "generic"


def _token(value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]
    readable = urllib.parse.quote(value.strip()[:48], safe="-._~")
    return f"{readable}-{digest}" if readable else f"sha256-{digest}"


def stable_uri(base_uri: str, project_id: str, kind: str, stable_id: str) -> str:
    host = (urllib.parse.urlsplit(base_uri).hostname or "").lower().rstrip(".")
    if host == "example" or host.endswith(".example"):
        raise ValueError("RDF resource identity requires a non-placeholder base URI")
    return "/".join(
        [base_uri.rstrip("/"), urllib.parse.quote(project_id, safe="-_"), kind, _token(stable_id)]
    )


def _language(value: str | None) -> str | None:
    return value.split("-")[0].lower() if value else None


def _review(value: str | None) -> str:
    allowed = {"PROVISIONAL", "ACCEPTED", "REJECTED", "REVISED", "CANONICAL", "SUPERSEDED"}
    return value if value in allowed else "PROVISIONAL"


def materialize_record(
    record: CanonicalRecord,
    *,
    project_id: str,
    base_uri: str = DEFAULT_RESOURCE_BASE,
    run_id: str | None = None,
):
    """Deterministically project a canonical record into one named RDF graph."""
    rdflib = _require_rdflib()
    dataset = rdflib.Dataset()
    graph_id = rdflib.URIRef(stable_uri(base_uri, project_id, "graph", run_id or record.source_url))
    graph = dataset.graph(graph_id)
    rdf = rdflib.namespace.RDF
    rdfs = rdflib.namespace.RDFS
    ns = rdflib.Namespace(LACLAUGPT)
    prov = rdflib.Namespace(PROV)
    dct = rdflib.Namespace(DCTERMS)
    schema = rdflib.Namespace(SCHEMA)
    oa = rdflib.Namespace(OA)
    skos = rdflib.Namespace(SKOS)
    for prefix, namespace in {
        "laclaugpt": ns,
        "prov": prov,
        "dcterms": dct,
        "schema": schema,
        "oa": oa,
        "skos": skos,
    }.items():
        dataset.bind(prefix, namespace)

    source = rdflib.URIRef(stable_uri(base_uri, project_id, "source", record.source_url))
    graph.add((source, rdf.type, prov.Entity))
    graph.add((source, rdf.type, schema.CreativeWork))
    graph.add((source, dct.identifier, rdflib.Literal(record.source_url)))
    if record.content.title:
        graph.add(
            (
                source,
                dct.title,
                rdflib.Literal(
                    record.content.title,
                    lang=_language(record.content.language or record.source.language),
                ),
            )
        )
    if record.source.language or record.content.language:
        graph.add(
            (
                source,
                dct.language,
                rdflib.Literal(record.content.language or record.source.language),
            )
        )
    if record.source.created_at:
        graph.add((source, dct.created, rdflib.Literal(record.source.created_at.isoformat())))
    if record.source.author:
        graph.add((source, dct.creator, rdflib.Literal(record.source.author)))
    for key, value in sorted(record.source_native_ids.items()):
        graph.add((source, dct.identifier, rdflib.Literal(f"{key}:{value}")))

    # Phase 1: record-level analytical summary text and the explicit uncertainty
    # record (issue #144). Uncertainty and abstentions are first-class research
    # output (abstention is a valid result), so they are projected rather than
    # dropped.
    if record.analysis.summary:
        graph.add(
            (
                source,
                ns.analysisSummary,
                rdflib.Literal(record.analysis.summary, lang=_language(record.source.language)),
            )
        )
    for note in record.analysis.uncertainty:
        graph.add((source, ns.uncertainty, rdflib.Literal(note)))
    for note in record.analysis.abstentions:
        graph.add((source, ns.abstention, rdflib.Literal(note)))

    run_key = run_id or f"rdf:{record.source_url}:{record.schema_version}:{RDF_PROFILE_VERSION}"
    run = rdflib.URIRef(stable_uri(base_uri, project_id, "activity", run_key))
    graph.add((run, rdf.type, prov.Activity))
    graph.add((run, dct.identifier, rdflib.Literal(run_key)))
    graph.add((run, dct.hasVersion, rdflib.Literal(RDF_PROFILE_VERSION)))
    graph.add((run, prov.used, source))

    prov_uris: dict[str, Any] = {}
    for item in record.provenance:
        activity = rdflib.URIRef(stable_uri(base_uri, project_id, "activity", item.provenance_id))
        prov_uris[item.provenance_id] = activity
        graph.add((activity, rdf.type, prov.Activity))
        graph.add((activity, dct.identifier, rdflib.Literal(item.provenance_id)))
        graph.add((activity, dct.type, rdflib.Literal(item.method)))
        graph.add((activity, prov.used, source))
        if item.model:
            agent = rdflib.URIRef(stable_uri(base_uri, project_id, "agent", f"model:{item.model}"))
            graph.add((agent, rdf.type, prov.Agent))
            graph.add((agent, rdfs.label, rdflib.Literal(item.model)))
            graph.add((activity, prov.wasAssociatedWith, agent))

    evidence_uris: dict[str, Any] = {}
    for evidence in record.evidence:
        ev = rdflib.URIRef(stable_uri(base_uri, project_id, "evidence", evidence.evidence_id))
        evidence_uris[evidence.evidence_id] = ev
        graph.add((ev, rdf.type, oa.Annotation))
        graph.add((ev, dct.identifier, rdflib.Literal(evidence.evidence_id)))
        graph.add((ev, oa.hasSource, source))
        if evidence.quote is not None:
            body = rdflib.BNode()
            graph.add((ev, oa.hasBody, body))
            graph.add(
                (
                    body,
                    rdf.value,
                    rdflib.Literal(evidence.quote, lang=_language(record.source.language)),
                )
            )
        if evidence.start_offset is not None or evidence.end_offset is not None:
            target, selector = rdflib.BNode(), rdflib.BNode()
            graph.add((ev, oa.hasTarget, target))
            graph.add((target, oa.hasSource, source))
            graph.add((target, oa.hasSelector, selector))
            graph.add((selector, rdf.type, oa.TextPositionSelector))
            if evidence.start_offset is not None:
                graph.add((selector, oa.start, rdflib.Literal(evidence.start_offset)))
            if evidence.end_offset is not None:
                graph.add((selector, oa.end, rdflib.Literal(evidence.end_offset)))
        graph.add((ev, prov.wasGeneratedBy, prov_uris.get(evidence.provenance_id, run)))

    object_uris: dict[str, Any] = {}
    object_groups = [
        (record.analysis.formations, ns.DiscourseFormation),
        # The demand is a discourse-theoretical object in its own right (#918); it was
        # proposed by the discourse stage and missing from every projection.
        (record.analysis.demands, ns.Demand),
        (record.analysis.signifiers, ns.Signifier),
        (record.analysis.nodal_points, ns.NodalPoint),
        (record.analysis.floating_signifiers, ns.FloatingSignifier),
        (record.analysis.empty_signifier_candidates, ns.EmptySignifier),
        (record.analysis.frontier, ns.DiscursiveFrontier),
        # Phase 1 analytical objects (issue #144). These are produced by the
        # default pipeline's discourse/postprocess stages and were previously
        # dropped from the RDF projection.
        (record.analysis.imaginaries, ns.SociotechnicalImaginary),
        # Phase 1 codes collective subjects (#452). The legacy `us`/`them` pair is
        # still projected when a historical record carries it, but new records do
        # not write it: `them` never had a producer, and the opposed pole is an
        # antagonism target_ref where the source states one.
        (record.analysis.collective_subjects, ns.CollectiveSubject),
        (record.analysis.us, ns.CollectiveSubject),
        (record.analysis.them, ns.Other),
        (record.analysis.affects, ns.Affect),
    ]
    for objects, rdf_type in object_groups:
        for obj in objects:
            node = rdflib.URIRef(stable_uri(base_uri, project_id, "concept", obj.object_id))
            object_uris[obj.object_id] = node
            graph.add((node, rdf.type, rdf_type))
            graph.add((node, rdf.type, skos.Concept))
            graph.add((node, dct.identifier, rdflib.Literal(obj.object_id)))
            graph.add(
                (
                    node,
                    skos.prefLabel,
                    rdflib.Literal(obj.label, lang=_language(record.source.language)),
                )
            )
            graph.add((node, ns.reviewState, rdflib.Literal(_review(obj.review_status))))
            if obj.confidence is not None:
                graph.add((node, ns.confidence, rdflib.Literal(obj.confidence)))
            if obj.uncertainty:
                graph.add((node, ns.uncertainty, rdflib.Literal(obj.uncertainty)))
            if obj.description:
                graph.add(
                    (
                        node,
                        dct.description,
                        rdflib.Literal(obj.description, lang=_language(record.source.language)),
                    )
                )
            # Corpus-level validation flags (e.g. floating/empty signifier
            # candidates) must survive projection so a consumer does not treat a
            # document-level candidate as a corpus-established finding.
            if obj.metadata.get("corpus_validation_required"):
                graph.add((node, ns.corpusValidationRequired, rdflib.Literal(True)))
            graph.add((node, prov.wasGeneratedBy, prov_uris.get(obj.provenance_id, run)))
            for evidence_id in obj.evidence_ids:
                if evidence_id in evidence_uris:
                    graph.add((node, ns.hasEvidence, evidence_uris[evidence_id]))

    for entity in record.analysis.entities:
        node = rdflib.URIRef(stable_uri(base_uri, project_id, "entity", entity.entity_id))
        object_uris[entity.entity_id] = node
        kind = (entity.entity_type or "Thing").casefold()
        rdf_type = (
            schema.Person
            if kind in {"person", "per"}
            else schema.Organization
            if kind in {"organization", "org"}
            else schema.Thing
        )
        graph.add((node, rdf.type, rdf_type))
        graph.add((node, dct.identifier, rdflib.Literal(entity.entity_id)))
        graph.add(
            (
                node,
                schema.name,
                rdflib.Literal(entity.label, lang=_language(record.source.language)),
            )
        )
        graph.add((node, ns.reviewState, rdflib.Literal(_review(entity.review_status))))
        graph.add((node, prov.wasGeneratedBy, prov_uris.get(entity.provenance_id, run)))

    relations = (
        list(record.analysis.relations)
        + list(record.analysis.antagonisms)
        + list(record.analysis.actor_entity_relations)
    )
    for relation in relations:
        art = rdflib.URIRef(stable_uri(base_uri, project_id, "articulation", relation.relation_id))
        left = object_uris.get(relation.source_ref) or rdflib.URIRef(
            stable_uri(base_uri, project_id, "concept", relation.source_ref)
        )
        right = object_uris.get(relation.target_ref) or rdflib.URIRef(
            stable_uri(base_uri, project_id, "concept", relation.target_ref)
        )
        graph.add((art, rdf.type, ns.Articulation))
        graph.add((art, dct.identifier, rdflib.Literal(relation.relation_id)))
        graph.add((art, dct.type, rdflib.Literal(relation.relation_type)))
        graph.add((art, ns.articulates, left))
        graph.add((art, ns.articulates, right))
        graph.add((art, ns.reviewState, rdflib.Literal(_review(relation.review_status))))
        graph.add((art, prov.wasGeneratedBy, prov_uris.get(relation.provenance_id, run)))
        for evidence_id in relation.evidence_ids:
            if evidence_id in evidence_uris:
                graph.add((art, ns.hasEvidence, evidence_uris[evidence_id]))

    # Phase 1: equivalence / difference chains (issue #144). A chain is not a
    # single articulation: it groups heterogeneous members, so it is projected as
    # its own resource whose membership is preserved as explicit edges.
    for chain in list(record.analysis.equivalence_chains) + list(record.analysis.difference_chains):
        chain_node = rdflib.URIRef(stable_uri(base_uri, project_id, "chain", chain.chain_id))
        chain_type = (
            ns.EquivalenceChain if chain.chain_type == "equivalence" else ns.DifferenceChain
        )
        graph.add((chain_node, rdf.type, chain_type))
        graph.add((chain_node, rdf.type, ns.RelationChain))
        graph.add((chain_node, dct.identifier, rdflib.Literal(chain.chain_id)))
        graph.add((chain_node, dct.type, rdflib.Literal(chain.chain_type)))
        graph.add((chain_node, ns.reviewState, rdflib.Literal(_review(chain.review_status))))
        graph.add((chain_node, prov.wasGeneratedBy, prov_uris.get(chain.provenance_id, run)))
        for member_ref in chain.member_refs:
            member = object_uris.get(member_ref) or rdflib.URIRef(
                stable_uri(base_uri, project_id, "concept", member_ref)
            )
            graph.add((chain_node, ns.hasMember, member))
        for evidence_id in chain.evidence_ids:
            if evidence_id in evidence_uris:
                graph.add((chain_node, ns.hasEvidence, evidence_uris[evidence_id]))

    # Phase 1: descriptive topics. These are descriptive computation, NOT
    # discourse-theoretical categories, so they are SKOS concepts typed
    # laclaugpt:Topic with no formation/articulation semantics (issue #144).
    for topic in record.analysis.topics:
        topic_id = getattr(topic, "topic_id", None) or getattr(topic, "id", None)
        label = getattr(topic, "canonical_label", None) or getattr(topic, "label", None)
        if not topic_id or not label:
            continue
        node = rdflib.URIRef(stable_uri(base_uri, project_id, "topic", topic_id))
        graph.add((node, rdf.type, ns.Topic))
        graph.add((node, rdf.type, skos.Concept))
        graph.add((node, dct.identifier, rdflib.Literal(topic_id)))
        graph.add(
            (node, skos.prefLabel, rdflib.Literal(label, lang=_language(record.source.language)))
        )
        graph.add((node, ns.descriptive, rdflib.Literal(True)))

    # Phase 1: sentiments and stances. Policy (issue #144): these ARE projected,
    # but explicitly typed as descriptive observations, never as affect or
    # antagonism. Sentiment polarity is not affective investment and must not be
    # readable as a discourse-theoretical claim in the graph.
    for kind, objects in (
        ("sentiment", record.analysis.sentiments),
        ("stance", record.analysis.stances),
    ):
        for obj in objects:
            node = rdflib.URIRef(stable_uri(base_uri, project_id, kind, obj.object_id))
            object_uris[obj.object_id] = node
            graph.add((node, rdf.type, ns.DescriptiveObservation))
            graph.add((node, rdf.type, skos.Concept))
            graph.add((node, dct.identifier, rdflib.Literal(obj.object_id)))
            graph.add((node, dct.type, rdflib.Literal(kind)))
            graph.add(
                (
                    node,
                    skos.prefLabel,
                    rdflib.Literal(obj.label, lang=_language(record.source.language)),
                )
            )
            graph.add((node, ns.descriptive, rdflib.Literal(True)))
            graph.add((node, ns.reviewState, rdflib.Literal(_review(obj.review_status))))
            if obj.confidence is not None:
                graph.add((node, ns.confidence, rdflib.Literal(obj.confidence)))
            if obj.uncertainty:
                graph.add((node, ns.uncertainty, rdflib.Literal(obj.uncertainty)))
            graph.add((node, prov.wasGeneratedBy, prov_uris.get(obj.provenance_id, run)))
            for evidence_id in obj.evidence_ids:
                if evidence_id in evidence_uris:
                    graph.add((node, ns.hasEvidence, evidence_uris[evidence_id]))

    # Phase 1: descriptive themes (issue #144). Projected as descriptive
    # observations for the same reason as sentiments/stances.
    for obj in record.analysis.themes:
        node = rdflib.URIRef(stable_uri(base_uri, project_id, "theme", obj.object_id))
        object_uris.setdefault(obj.object_id, node)
        graph.add((node, rdf.type, ns.DescriptiveObservation))
        graph.add((node, rdf.type, skos.Concept))
        graph.add((node, dct.identifier, rdflib.Literal(obj.object_id)))
        graph.add((node, dct.type, rdflib.Literal("theme")))
        graph.add(
            (
                node,
                skos.prefLabel,
                rdflib.Literal(obj.label, lang=_language(record.source.language)),
            )
        )
        graph.add((node, ns.descriptive, rdflib.Literal(True)))
        graph.add((node, ns.reviewState, rdflib.Literal(_review(obj.review_status))))
        graph.add((node, prov.wasGeneratedBy, prov_uris.get(obj.provenance_id, run)))
        for evidence_id in obj.evidence_ids:
            if evidence_id in evidence_uris:
                graph.add((node, ns.hasEvidence, evidence_uris[evidence_id]))

    # Phase 1: formula of populism (issue #144). Projected as a structured
    # resource so the Us/Frontier components and the populist verdict survive;
    # only evidenced components present on the canonical record are emitted.
    formula = record.analysis.formula_of_populism
    if isinstance(formula, dict) and formula:
        formula_node = rdflib.URIRef(stable_uri(base_uri, project_id, "formula", record.source_url))
        graph.add((formula_node, rdf.type, ns.FormulaOfPopulism))
        graph.add((formula_node, dct.identifier, rdflib.Literal("formula_of_populism")))
        graph.add((formula_node, prov.wasGeneratedBy, run))
        if "populist" in formula and formula.get("populist") is not None:
            graph.add((formula_node, ns.populist, rdflib.Literal(bool(formula.get("populist")))))
        if formula.get("non_populist_reason"):
            graph.add(
                (formula_node, ns.nonPopulistReason, rdflib.Literal(formula["non_populist_reason"]))
            )
        for key, value in sorted(formula.items()):
            if key in {"populist", "non_populist_reason"} or value in (None, "", [], {}):
                continue
            graph.add((formula_node, ns.formulaComponent, rdflib.Literal(f"{key}:{value}")))
    return dataset
