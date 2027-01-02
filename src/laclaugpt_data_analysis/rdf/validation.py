"""SHACL validation reports and dataset serialization for materialized RDF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import LACLAUGPT, PROV, _require_rdflib


@dataclass(frozen=True)
class ValidationIssue:
    focus_node: str
    path: str
    message: str
    severity: str = "Violation"


@dataclass(frozen=True)
class ValidationReport:
    conforms: bool
    issues: tuple[ValidationIssue, ...] = ()
    text: str = ""


def validate_dataset(dataset, *, shapes_path: str | Path | None = None) -> ValidationReport:
    """Validate the parent profile baseline, optionally using its SHACL file via PySHACL."""
    rdflib = _require_rdflib()
    if shapes_path:
        try:
            from pyshacl import validate
        except ImportError as exc:  # pragma: no cover - optional dependency path
            raise RuntimeError("SHACL validation requires pyshacl") from exc
        shapes = rdflib.Graph().parse(str(shapes_path), format="turtle")
        conforms, report_graph, report_text = validate(dataset, shacl_graph=shapes, advanced=True)
        sh = rdflib.Namespace("http://www.w3.org/ns/shacl#")
        issues = []
        for result in report_graph.subjects(rdflib.namespace.RDF.type, sh.ValidationResult):
            issues.append(
                ValidationIssue(
                    next((str(x) for x in report_graph.objects(result, sh.focusNode)), ""),
                    next((str(x) for x in report_graph.objects(result, sh.resultPath)), ""),
                    next(
                        (str(x) for x in report_graph.objects(result, sh.resultMessage)),
                        "SHACL validation failure",
                    ),
                    next(
                        (str(x) for x in report_graph.objects(result, sh.resultSeverity)),
                        "Violation",
                    ),
                )
            )
        return ValidationReport(bool(conforms), tuple(issues), str(report_text))

    ns = rdflib.Namespace(LACLAUGPT)
    prov = rdflib.Namespace(PROV)
    issues: list[ValidationIssue] = []
    for graph in dataset.graphs():
        for node in graph.subjects(rdflib.namespace.RDF.type, ns.Articulation):
            if len(set(graph.objects(node, ns.articulates))) < 2:
                issues.append(
                    ValidationIssue(
                        str(node),
                        f"{LACLAUGPT}articulates",
                        "An articulation must connect at least two articulated resources.",
                    )
                )
            if not any(graph.objects(node, prov.wasGeneratedBy)):
                issues.append(
                    ValidationIssue(
                        str(node),
                        f"{PROV}wasGeneratedBy",
                        "An analytical articulation must retain generation provenance.",
                    )
                )
            states = [str(x) for x in graph.objects(node, ns.reviewState)]
            if not states:
                issues.append(
                    ValidationIssue(
                        str(node),
                        f"{LACLAUGPT}reviewState",
                        "Articulation review state is required.",
                    )
                )
            elif any(
                x
                not in {"PROVISIONAL", "ACCEPTED", "REJECTED", "REVISED", "CANONICAL", "SUPERSEDED"}
                for x in states
            ):
                issues.append(
                    ValidationIssue(
                        str(node), f"{LACLAUGPT}reviewState", "Invalid articulation review state."
                    )
                )
        for rdf_type in (ns.EmptySignifier, ns.FloatingSignifier, ns.NodalPoint):
            for node in graph.subjects(rdflib.namespace.RDF.type, rdf_type):
                if not any(graph.objects(node, prov.wasGeneratedBy)):
                    issues.append(
                        ValidationIssue(
                            str(node),
                            f"{PROV}wasGeneratedBy",
                            "Theory-specific signifier-role claims must retain provenance.",
                        )
                    )
                if not any(graph.objects(node, ns.reviewState)):
                    issues.append(
                        ValidationIssue(
                            str(node),
                            f"{LACLAUGPT}reviewState",
                            "Theory-specific signifier-role claims must retain review state.",
                        )
                    )
        # Phase 1 analytical objects and relation chains (issue #144).
        phase1_classes = (
            ns.Discourse,
            ns.SociotechnicalImaginary,
            ns.CollectiveSubject,
            ns.Other,
            ns.Affect,
            ns.DiscourseFormation,
            ns.Signifier,
            ns.DiscursiveFrontier,
            ns.Demand,
        )
        for rdf_type in phase1_classes:
            for node in graph.subjects(rdflib.namespace.RDF.type, rdf_type):
                if not any(graph.objects(node, prov.wasGeneratedBy)):
                    issues.append(
                        ValidationIssue(
                            str(node),
                            f"{PROV}wasGeneratedBy",
                            "A Phase 1 discourse-theoretical object must retain generation provenance.",
                        )
                    )
                if not any(graph.objects(node, ns.reviewState)):
                    issues.append(
                        ValidationIssue(
                            str(node),
                            f"{LACLAUGPT}reviewState",
                            "A Phase 1 discourse-theoretical object must retain review state.",
                        )
                    )
        for node in graph.subjects(rdflib.namespace.RDF.type, ns.RelationChain):
            if len(set(graph.objects(node, ns.hasMember))) < 2:
                issues.append(
                    ValidationIssue(
                        str(node),
                        f"{LACLAUGPT}hasMember",
                        "An equivalence/difference chain must retain at least two members.",
                    )
                )
            if not any(graph.objects(node, prov.wasGeneratedBy)):
                issues.append(
                    ValidationIssue(
                        str(node),
                        f"{PROV}wasGeneratedBy",
                        "A relation chain must retain generation provenance.",
                    )
                )
        for node in graph.subjects(rdflib.namespace.RDF.type, ns.FormulaOfPopulism):
            if not any(graph.objects(node, prov.wasGeneratedBy)):
                issues.append(
                    ValidationIssue(
                        str(node),
                        f"{PROV}wasGeneratedBy",
                        "The Formula of Populism projection must retain generation provenance.",
                    )
                )
        # Descriptive observations must be explicitly marked descriptive so a
        # consumer cannot read polarity as affective investment.
        for rdf_type in (ns.DescriptiveObservation, ns.Topic):
            for node in graph.subjects(rdflib.namespace.RDF.type, rdf_type):
                if not any(graph.objects(node, ns.descriptive)):
                    issues.append(
                        ValidationIssue(
                            str(node),
                            f"{LACLAUGPT}descriptive",
                            "A descriptive observation must be explicitly marked descriptive.",
                        )
                    )
    return ValidationReport(not issues, tuple(issues), "\n".join(x.message for x in issues))


def _union_graph(dataset):
    rdflib = _require_rdflib()
    graph = rdflib.Graph()
    for context in dataset.graphs():
        for triple in context:
            graph.add(triple)
    for prefix, namespace in dataset.namespaces():
        graph.bind(prefix, namespace)
    return graph


def serialize_dataset(dataset, format_name: str) -> str:
    aliases = {
        "json-ld": "json-ld",
        "jsonld": "json-ld",
        "turtle": "turtle",
        "ttl": "turtle",
        "nquads": "nquads",
        "nq": "nquads",
        "ntriples": "nt",
        "n-triples": "nt",
        "nt": "nt",
        "trig": "trig",
        "rdfxml": "xml",
        "rdf/xml": "xml",
    }
    fmt = aliases.get(format_name.casefold())
    if fmt is None:
        raise ValueError(f"unsupported RDF format: {format_name}")
    target = dataset if fmt in {"nquads", "trig", "json-ld"} else _union_graph(dataset)
    value = target.serialize(format=fmt)
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)
