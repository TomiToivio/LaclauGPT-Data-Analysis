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


class _Terms:
    """The vocabulary handles a projection needs, resolved once per call."""

    def __init__(self, rdflib):
        self.rdflib = rdflib
        self.rdf = rdflib.namespace.RDF
        self.rdfs = rdflib.namespace.RDFS
        self.ns = rdflib.Namespace(LACLAUGPT)
        self.prov = rdflib.Namespace(PROV)
        self.dct = rdflib.Namespace(DCTERMS)
        self.schema = rdflib.Namespace(SCHEMA)
        self.oa = rdflib.Namespace(OA)
        self.skos = rdflib.Namespace(SKOS)


class _Projection:
    """What one record projection carries: terms, its graph, its identity and what is minted so far."""

    def __init__(
        self,
        terms: _Terms,
        graph,
        record: CanonicalRecord,
        *,
        project_id: str,
        base_uri: str,
        run,
        source,
    ):
        self.terms = terms
        self.graph = graph
        self.record = record
        self.project_id = project_id
        self.base_uri = base_uri
        self.run = run
        self.source = source
        self.prov_uris: dict[str, Any] = {}
        self.evidence_uris: dict[str, Any] = {}
        self.object_uris: dict[str, Any] = {}

    def uri(self, kind: str, stable_id: str):
        return self.terms.rdflib.URIRef(stable_uri(self.base_uri, self.project_id, kind, stable_id))

    def literal(self, value: Any, *, lang: str | None = None):
        return self.terms.rdflib.Literal(value, lang=lang)

    def generated_by(self, provenance_id: str):
        return self.prov_uris.get(provenance_id, self.run)


def _bind_prefixes(dataset, terms: _Terms) -> None:
    for prefix, namespace in {
        "laclaugpt": terms.ns,
        "prov": terms.prov,
        "dcterms": terms.dct,
        "schema": terms.schema,
        "oa": terms.oa,
        "skos": terms.skos,
    }.items():
        dataset.bind(prefix, namespace)


def _project_source(p: _Projection) -> None:
    """The source entity: what kind of thing it is, its title, language, date, author and ids."""
    t = p.terms
    record = p.record
    g = p.graph
    g.add((p.source, t.rdf.type, t.prov.Entity))
    g.add((p.source, t.rdf.type, t.schema.CreativeWork))
    g.add((p.source, t.dct.identifier, p.literal(record.source_url)))
    if record.content.title:
        g.add(
            (
                p.source,
                t.dct.title,
                p.literal(
                    record.content.title,
                    lang=_language(record.content.language or record.source.language),
                ),
            )
        )
    if record.source.language or record.content.language:
        g.add(
            (
                p.source,
                t.dct.language,
                p.literal(record.content.language or record.source.language),
            )
        )
    if record.source.created_at:
        g.add((p.source, t.dct.created, p.literal(record.source.created_at.isoformat())))
    if record.source.author:
        g.add((p.source, t.dct.creator, p.literal(record.source.author)))
    for key, value in sorted(record.source_native_ids.items()):
        g.add((p.source, t.dct.identifier, p.literal(f"{key}:{value}")))


def _project_summary(p: _Projection) -> None:
    """Record-level summary, uncertainty and abstentions (#144).

    Uncertainty and abstentions are first-class research output (abstention is a valid
    result), so they are projected rather than dropped.
    """
    t = p.terms
    record = p.record
    g = p.graph
    if record.analysis.summary:
        g.add(
            (
                p.source,
                t.ns.analysisSummary,
                p.literal(record.analysis.summary, lang=_language(record.source.language)),
            )
        )
    for note in record.analysis.uncertainty:
        g.add((p.source, t.ns.uncertainty, p.literal(note)))
    for note in record.analysis.abstentions:
        g.add((p.source, t.ns.abstention, p.literal(note)))


def _project_provenance(p: _Projection) -> None:
    """One prov:Activity per provenance entry, with the model as its prov:Agent when known."""
    t = p.terms
    g = p.graph
    for item in p.record.provenance:
        activity = p.uri("activity", item.provenance_id)
        p.prov_uris[item.provenance_id] = activity
        g.add((activity, t.rdf.type, t.prov.Activity))
        g.add((activity, t.dct.identifier, p.literal(item.provenance_id)))
        g.add((activity, t.dct.type, p.literal(item.method)))
        g.add((activity, t.prov.used, p.source))
        if item.model:
            agent = p.uri("agent", f"model:{item.model}")
            g.add((agent, t.rdf.type, t.prov.Agent))
            g.add((agent, t.rdfs.label, p.literal(item.model)))
            g.add((activity, t.prov.wasAssociatedWith, agent))


def _project_evidence(p: _Projection) -> None:
    """One oa:Annotation per evidence item, with its quote body and text-position selector."""
    t = p.terms
    g = p.graph
    rdflib = t.rdflib
    record = p.record
    for evidence in record.evidence:
        ev = p.uri("evidence", evidence.evidence_id)
        p.evidence_uris[evidence.evidence_id] = ev
        g.add((ev, t.rdf.type, t.oa.Annotation))
        g.add((ev, t.dct.identifier, p.literal(evidence.evidence_id)))
        g.add((ev, t.oa.hasSource, p.source))
        if evidence.quote is not None:
            body = rdflib.BNode()
            g.add((ev, t.oa.hasBody, body))
            g.add(
                (
                    body,
                    t.rdf.value,
                    p.literal(evidence.quote, lang=_language(record.source.language)),
                )
            )
        if evidence.start_offset is not None or evidence.end_offset is not None:
            target, selector = rdflib.BNode(), rdflib.BNode()
            g.add((ev, t.oa.hasTarget, target))
            g.add((target, t.oa.hasSource, p.source))
            g.add((target, t.oa.hasSelector, selector))
            g.add((selector, t.rdf.type, t.oa.TextPositionSelector))
            if evidence.start_offset is not None:
                g.add((selector, t.oa.start, p.literal(evidence.start_offset)))
            if evidence.end_offset is not None:
                g.add((selector, t.oa.end, p.literal(evidence.end_offset)))
        g.add((ev, t.prov.wasGeneratedBy, p.generated_by(evidence.provenance_id)))


def _project_analytical_objects(p: _Projection) -> None:
    """Discourse-theoretical and Phase 1 analytical objects as SKOS concepts under one type each.

    The demand is a discourse-theoretical object in its own right (#918); the Phase 1
    objects come from the default pipeline's discourse/postprocess stages and were
    previously dropped from the RDF projection. The legacy `us`/`them` pair is still
    projected when a historical record carries it (#452). Corpus-level validation flags
    (e.g. floating/empty signifier candidates) must survive projection so a consumer does
    not treat a document-level candidate as a corpus-established finding.
    """
    t = p.terms
    g = p.graph
    analysis = p.record.analysis
    object_groups = [
        (analysis.formations, t.ns.DiscourseFormation),
        (analysis.demands, t.ns.Demand),
        (analysis.signifiers, t.ns.Signifier),
        (analysis.nodal_points, t.ns.NodalPoint),
        (analysis.floating_signifiers, t.ns.FloatingSignifier),
        (analysis.empty_signifier_candidates, t.ns.EmptySignifier),
        (analysis.frontier, t.ns.DiscursiveFrontier),
        (analysis.imaginaries, t.ns.SociotechnicalImaginary),
        (analysis.collective_subjects, t.ns.CollectiveSubject),
        (analysis.us, t.ns.CollectiveSubject),
        (analysis.them, t.ns.Other),
        (analysis.affects, t.ns.Affect),
    ]
    for objects, rdf_type in object_groups:
        for obj in objects:
            node = p.uri("concept", obj.object_id)
            p.object_uris[obj.object_id] = node
            g.add((node, t.rdf.type, rdf_type))
            g.add((node, t.rdf.type, t.skos.Concept))
            g.add((node, t.dct.identifier, p.literal(obj.object_id)))
            g.add(
                (
                    node,
                    t.skos.prefLabel,
                    p.literal(obj.label, lang=_language(p.record.source.language)),
                )
            )
            g.add((node, t.ns.reviewState, p.literal(_review(obj.review_status))))
            if obj.confidence is not None:
                g.add((node, t.ns.confidence, p.literal(obj.confidence)))
            if obj.uncertainty:
                g.add((node, t.ns.uncertainty, p.literal(obj.uncertainty)))
            if obj.description:
                g.add(
                    (
                        node,
                        t.dct.description,
                        p.literal(obj.description, lang=_language(p.record.source.language)),
                    )
                )
            if obj.metadata.get("corpus_validation_required"):
                g.add((node, t.ns.corpusValidationRequired, p.literal(True)))
            g.add((node, t.prov.wasGeneratedBy, p.generated_by(obj.provenance_id)))
            for evidence_id in obj.evidence_ids:
                if evidence_id in p.evidence_uris:
                    g.add((node, t.ns.hasEvidence, p.evidence_uris[evidence_id]))


def _entity_type(t: _Terms, entity) -> Any:
    kind = (entity.entity_type or "Thing").casefold()
    if kind in {"person", "per"}:
        return t.schema.Person
    if kind in {"organization", "org"}:
        return t.schema.Organization
    return t.schema.Thing


def _project_entities(p: _Projection) -> None:
    """Entities become schema.org resources (person, organisation, thing) with a review state."""
    t = p.terms
    g = p.graph
    for entity in p.record.analysis.entities:
        node = p.uri("entity", entity.entity_id)
        p.object_uris[entity.entity_id] = node
        g.add((node, t.rdf.type, _entity_type(t, entity)))
        g.add((node, t.dct.identifier, p.literal(entity.entity_id)))
        g.add(
            (
                node,
                t.schema.name,
                p.literal(entity.label, lang=_language(p.record.source.language)),
            )
        )
        g.add((node, t.ns.reviewState, p.literal(_review(entity.review_status))))
        g.add((node, t.prov.wasGeneratedBy, p.generated_by(entity.provenance_id)))


def _project_relations(p: _Projection) -> None:
    """Articulations, antagonisms and actor-entity relations as laclaugpt:Articulation edges."""
    t = p.terms
    g = p.graph
    analysis = p.record.analysis
    relations = (
        list(analysis.relations)
        + list(analysis.antagonisms)
        + list(analysis.actor_entity_relations)
    )
    for relation in relations:
        art = p.uri("articulation", relation.relation_id)
        left = p.object_uris.get(relation.source_ref) or p.uri("concept", relation.source_ref)
        right = p.object_uris.get(relation.target_ref) or p.uri("concept", relation.target_ref)
        g.add((art, t.rdf.type, t.ns.Articulation))
        g.add((art, t.dct.identifier, p.literal(relation.relation_id)))
        g.add((art, t.dct.type, p.literal(relation.relation_type)))
        g.add((art, t.ns.articulates, left))
        g.add((art, t.ns.articulates, right))
        g.add((art, t.ns.reviewState, p.literal(_review(relation.review_status))))
        g.add((art, t.prov.wasGeneratedBy, p.generated_by(relation.provenance_id)))
        for evidence_id in relation.evidence_ids:
            if evidence_id in p.evidence_uris:
                g.add((art, t.ns.hasEvidence, p.evidence_uris[evidence_id]))


def _project_chains(p: _Projection) -> None:
    """Equivalence / difference chains (#144) as their own resource with explicit members.

    A chain is not a single articulation: it groups heterogeneous members, so its
    membership is preserved as explicit edges.
    """
    t = p.terms
    g = p.graph
    analysis = p.record.analysis
    for chain in list(analysis.equivalence_chains) + list(analysis.difference_chains):
        chain_node = p.uri("chain", chain.chain_id)
        chain_type = (
            t.ns.EquivalenceChain if chain.chain_type == "equivalence" else t.ns.DifferenceChain
        )
        g.add((chain_node, t.rdf.type, chain_type))
        g.add((chain_node, t.rdf.type, t.ns.RelationChain))
        g.add((chain_node, t.dct.identifier, p.literal(chain.chain_id)))
        g.add((chain_node, t.dct.type, p.literal(chain.chain_type)))
        g.add((chain_node, t.ns.reviewState, p.literal(_review(chain.review_status))))
        g.add((chain_node, t.prov.wasGeneratedBy, p.generated_by(chain.provenance_id)))
        for member_ref in chain.member_refs:
            member = p.object_uris.get(member_ref) or p.uri("concept", member_ref)
            g.add((chain_node, t.ns.hasMember, member))
        for evidence_id in chain.evidence_ids:
            if evidence_id in p.evidence_uris:
                g.add((chain_node, t.ns.hasEvidence, p.evidence_uris[evidence_id]))


def _project_topics(p: _Projection) -> None:
    """Descriptive topics (#144): SKOS concepts typed laclaugpt:Topic, not discourse categories.

    They are descriptive computation, NOT discourse-theoretical categories, so they carry no
    formation/articulation semantics.
    """
    t = p.terms
    g = p.graph
    for topic in p.record.analysis.topics:
        topic_id = getattr(topic, "topic_id", None) or getattr(topic, "id", None)
        label = getattr(topic, "canonical_label", None) or getattr(topic, "label", None)
        if not topic_id or not label:
            continue
        node = p.uri("topic", topic_id)
        g.add((node, t.rdf.type, t.ns.Topic))
        g.add((node, t.rdf.type, t.skos.Concept))
        g.add((node, t.dct.identifier, p.literal(topic_id)))
        g.add((node, t.skos.prefLabel, p.literal(label, lang=_language(p.record.source.language))))
        g.add((node, t.ns.descriptive, p.literal(True)))


def _project_descriptive_observations(p: _Projection) -> None:
    """Sentiments and stances (#144) as descriptive observations, never as affect or antagonism.

    Sentiment polarity is not affective investment and must not be readable as a
    discourse-theoretical claim in the graph.
    """
    t = p.terms
    g = p.graph
    for kind, objects in (
        ("sentiment", p.record.analysis.sentiments),
        ("stance", p.record.analysis.stances),
    ):
        for obj in objects:
            node = p.uri(kind, obj.object_id)
            p.object_uris[obj.object_id] = node
            g.add((node, t.rdf.type, t.ns.DescriptiveObservation))
            g.add((node, t.rdf.type, t.skos.Concept))
            g.add((node, t.dct.identifier, p.literal(obj.object_id)))
            g.add((node, t.dct.type, p.literal(kind)))
            g.add(
                (
                    node,
                    t.skos.prefLabel,
                    p.literal(obj.label, lang=_language(p.record.source.language)),
                )
            )
            g.add((node, t.ns.descriptive, p.literal(True)))
            g.add((node, t.ns.reviewState, p.literal(_review(obj.review_status))))
            if obj.confidence is not None:
                g.add((node, t.ns.confidence, p.literal(obj.confidence)))
            if obj.uncertainty:
                g.add((node, t.ns.uncertainty, p.literal(obj.uncertainty)))
            g.add((node, t.prov.wasGeneratedBy, p.generated_by(obj.provenance_id)))
            for evidence_id in obj.evidence_ids:
                if evidence_id in p.evidence_uris:
                    g.add((node, t.ns.hasEvidence, p.evidence_uris[evidence_id]))


def _project_themes(p: _Projection) -> None:
    """Descriptive themes (#144): projected as descriptive observations like sentiments/stances."""
    t = p.terms
    g = p.graph
    for obj in p.record.analysis.themes:
        node = p.uri("theme", obj.object_id)
        p.object_uris.setdefault(obj.object_id, node)
        g.add((node, t.rdf.type, t.ns.DescriptiveObservation))
        g.add((node, t.rdf.type, t.skos.Concept))
        g.add((node, t.dct.identifier, p.literal(obj.object_id)))
        g.add((node, t.dct.type, p.literal("theme")))
        g.add(
            (
                node,
                t.skos.prefLabel,
                p.literal(obj.label, lang=_language(p.record.source.language)),
            )
        )
        g.add((node, t.ns.descriptive, p.literal(True)))
        g.add((node, t.ns.reviewState, p.literal(_review(obj.review_status))))
        g.add((node, t.prov.wasGeneratedBy, p.generated_by(obj.provenance_id)))
        for evidence_id in obj.evidence_ids:
            if evidence_id in p.evidence_uris:
                g.add((node, t.ns.hasEvidence, p.evidence_uris[evidence_id]))


def _project_formula_of_populism(p: _Projection) -> None:
    """Formula of populism (#144) as a structured resource; only present components are emitted."""
    t = p.terms
    g = p.graph
    formula = p.record.analysis.formula_of_populism
    if not isinstance(formula, dict) or not formula:
        return
    formula_node = p.uri("formula", p.record.source_url)
    g.add((formula_node, t.rdf.type, t.ns.FormulaOfPopulism))
    g.add((formula_node, t.dct.identifier, p.literal("formula_of_populism")))
    g.add((formula_node, t.prov.wasGeneratedBy, p.run))
    if "populist" in formula and formula.get("populist") is not None:
        g.add((formula_node, t.ns.populist, p.literal(bool(formula.get("populist")))))
    if formula.get("non_populist_reason"):
        g.add((formula_node, t.ns.nonPopulistReason, p.literal(formula["non_populist_reason"])))
    for key, value in sorted(formula.items()):
        if key in {"populist", "non_populist_reason"} or value in (None, "", [], {}):
            continue
        g.add((formula_node, t.ns.formulaComponent, p.literal(f"{key}:{value}")))


def materialize_record(
    record: CanonicalRecord,
    *,
    project_id: str,
    base_uri: str = DEFAULT_RESOURCE_BASE,
    run_id: str | None = None,
):
    """Deterministically project a canonical record into one named RDF graph.

    The steps are the projection's sections, in the order a reader of the graph meets them:
    prefixes, the source entity, its analytical summary, the run activity, provenance,
    evidence, analytical objects, entities, relations, chains, topics, descriptive
    observations, themes, and the formula of populism.
    """
    rdflib = _require_rdflib()
    terms = _Terms(rdflib)
    dataset = rdflib.Dataset()
    graph_id = rdflib.URIRef(stable_uri(base_uri, project_id, "graph", run_id or record.source_url))
    graph = dataset.graph(graph_id)
    _bind_prefixes(dataset, terms)

    source = rdflib.URIRef(stable_uri(base_uri, project_id, "source", record.source_url))
    run_key = run_id or f"rdf:{record.source_url}:{record.schema_version}:{RDF_PROFILE_VERSION}"
    run = rdflib.URIRef(stable_uri(base_uri, project_id, "activity", run_key))
    projection = _Projection(
        terms, graph, record, project_id=project_id, base_uri=base_uri, run=run, source=source
    )

    _project_source(projection)
    _project_summary(projection)
    graph.add((run, terms.rdf.type, terms.prov.Activity))
    graph.add((run, terms.dct.identifier, projection.literal(run_key)))
    graph.add((run, terms.dct.hasVersion, projection.literal(RDF_PROFILE_VERSION)))
    graph.add((run, terms.prov.used, source))
    _project_provenance(projection)
    _project_evidence(projection)
    _project_analytical_objects(projection)
    _project_entities(projection)
    _project_relations(projection)
    _project_chains(projection)
    _project_topics(projection)
    _project_descriptive_observations(projection)
    _project_themes(projection)
    _project_formula_of_populism(projection)
    return dataset
