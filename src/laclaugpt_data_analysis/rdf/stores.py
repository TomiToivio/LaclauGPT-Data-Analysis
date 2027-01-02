"""RDF storage backends: protocol, file store, rdflib in-memory store, SPARQL store."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Protocol

from .config import RDFStoreConfig, _require_rdflib
from .validation import serialize_dataset


class RDFStore(Protocol):
    def healthcheck(self) -> dict[str, Any]: ...
    def add(self, dataset) -> dict[str, Any]: ...
    def query(self, sparql: str, *, limits: dict[str, int] | None = None) -> Any: ...
    def export(self, format_name: str = "nquads") -> str: ...


class FileRDFStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._dataset = None

    def healthcheck(self) -> dict[str, Any]:
        return {"ok": True, "backend": "file", "path": str(self.path)}

    def add(self, dataset) -> dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._dataset = dataset
        suffix = {
            ".jsonld": "json-ld",
            ".json": "json-ld",
            ".ttl": "turtle",
            ".nt": "nt",
            ".trig": "trig",
            ".rdf": "rdfxml",
        }.get(self.path.suffix.casefold(), "nquads")
        self.path.write_text(serialize_dataset(dataset, suffix), encoding="utf-8")
        return {"ok": True, "path": str(self.path)}

    def query(self, sparql: str, *, limits: dict[str, int] | None = None):
        if self._dataset is None:
            raise RuntimeError("file store has no loaded dataset")
        return self._dataset.query(sparql)

    def export(self, format_name: str = "nquads") -> str:
        if self._dataset is None:
            raise RuntimeError("file store has no loaded dataset")
        return serialize_dataset(self._dataset, format_name)


class RDFLibStore:
    def __init__(self):
        self.dataset = _require_rdflib().Dataset()

    def healthcheck(self) -> dict[str, Any]:
        return {"ok": True, "backend": "rdflib", "query": True, "named_graphs": True}

    def add(self, dataset) -> dict[str, Any]:
        count = 0
        for context in dataset.graphs():
            target = self.dataset.graph(context.identifier)
            for triple in context:
                target.add(triple)
                count += 1
        return {"ok": True, "triples": count}

    def query(self, sparql: str, *, limits: dict[str, int] | None = None):
        return self.dataset.query(sparql)

    def export(self, format_name: str = "nquads") -> str:
        return serialize_dataset(self.dataset, format_name)


class SPARQLStore:
    """Generic authenticated SPARQL query/update adapter using the Python stdlib."""

    def __init__(
        self, *, query_endpoint: str, update_endpoint: str | None = None, token: str | None = None
    ):
        self.query_endpoint, self.update_endpoint, self.token = (
            query_endpoint,
            update_endpoint,
            token,
        )

    def _request(self, url: str, data: bytes, content_type: str, accept: str) -> bytes:
        headers = {"Content-Type": content_type, "Accept": accept}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.read()

    def healthcheck(self) -> dict[str, Any]:
        try:
            self.query("ASK { ?s ?p ?o }")
            return {
                "ok": True,
                "backend": "sparql",
                "query": True,
                "update": bool(self.update_endpoint),
            }
        except Exception as exc:  # pragma: no cover - live network not used in CI
            return {"ok": False, "backend": "sparql", "error": type(exc).__name__}

    def add(self, dataset) -> dict[str, Any]:
        if not self.update_endpoint:
            raise RuntimeError("SPARQL update endpoint is not configured")
        update = f"INSERT DATA {{ {serialize_dataset(dataset, 'nquads')} }}".encode()
        self._request(self.update_endpoint, update, "application/sparql-update", "application/json")
        return {"ok": True}

    def query(self, sparql: str, *, limits: dict[str, int] | None = None) -> Any:
        text = sparql
        if limits and "limit" in limits and " limit " not in sparql.casefold():
            text = f"{sparql.rstrip()} LIMIT {int(limits['limit'])}"
        body = urllib.parse.urlencode({"query": text}).encode()
        raw = self._request(
            self.query_endpoint,
            body,
            "application/x-www-form-urlencoded",
            "application/sparql-results+json",
        )
        return json.loads(raw.decode())

    def export(self, format_name: str = "nquads") -> str:
        body = urllib.parse.urlencode(
            {"query": "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"}
        ).encode()
        return self._request(
            self.query_endpoint, body, "application/x-www-form-urlencoded", "application/n-quads"
        ).decode()


def build_store(config: RDFStoreConfig) -> RDFStore:
    backend = config.backend.casefold()
    if backend == "file":
        return FileRDFStore(config.path or "rdf/laclaugpt.nq")
    if backend in {"local", "rdflib"}:
        return RDFLibStore()
    if backend == "sparql":
        endpoint = config.query_endpoint or config.endpoint
        if not endpoint:
            raise ValueError("SPARQL backend requires query_endpoint or endpoint")
        return SPARQLStore(
            query_endpoint=endpoint, update_endpoint=config.update_endpoint, token=config.token
        )
    if backend == "oxigraph":
        raise RuntimeError("Oxigraph is an optional future adapter behind the RDFStore contract")
    raise ValueError(f"unknown RDF store backend: {config.backend}")
