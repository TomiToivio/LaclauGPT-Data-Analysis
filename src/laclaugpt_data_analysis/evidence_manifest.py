"""A trusted upstream evidence manifest between Stage 1 and Stage 2 (#853).

Stage 2 may only interpret what Stage 1 can show. Until now that was a convention: a Stage 2 prompt was told to
cite evidence IDs, and nothing checked that the IDs existed, that the text they came from had not changed since,
or that the prompts producing them were the accepted versions. This module makes the convention checkable.

Four things are recorded per source and sealed with one digest:

* **the text digest** — a source whose text changed after Stage 1 is not the same evidence;
* **the evidence references** — an ID plus a *kind* and a *locator*, because "evidence 7" without "where" cannot
  be re-read a year later;
* **the observations** — what the reading claims, each tied to the evidence it rests on;
* **the upstream provenance** — which prompt versions and which model produced it.

Verification is deliberately unforgiving. A manifest whose digest does not match its own content is refused
rather than repaired, an unknown evidence ID is refused rather than dropped, and a prompt set that is not the
accepted Stage 1 v2 set fails when the caller asks for the accepted set. Refusing loudly is what makes the
manifest worth having: a silent pass would certify anything.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Literal, Mapping

from pydantic import BaseModel, Field, field_validator, model_validator

MANIFEST_VERSION = "1"
SCHEMA_VERSION = "stage1-v2"

EvidenceKind = Literal[
    "quote", "transcript_span", "audio_anchor", "timecode", "image_region", "record"
]


class ManifestError(RuntimeError):
    """The manifest is malformed, tampered with, or describes another project."""


class UntrustedEvidenceError(ManifestError):
    """A citation names evidence the manifest does not contain."""


class PromptProvision(BaseModel):
    """One prompt resource that produced the upstream reading."""

    prompt_id: str
    version: str
    sha256: str

    @field_validator("prompt_id", "version", "sha256")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a prompt provision needs an id, a version and a hash")
        return value


class EvidenceRef(BaseModel):
    """One citable piece of Stage 1 evidence: an ID, what kind it is, and where to find it."""

    evidence_id: str
    kind: EvidenceKind
    locator: str
    source_id: str

    @field_validator("evidence_id", "locator", "source_id")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("evidence needs an id, a source and a locator")
        return value


class Observation(BaseModel):
    """A claim Stage 1 made, and the evidence it rests on."""

    observation_id: str
    text: str = ""
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("observation_id")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("an observation needs an id")
        return value


class SourceEvidence(BaseModel):
    """One source's Stage 1 evidence: its text digest, its modes, its observations and its references."""

    source_id: str
    project_id: str
    text_sha256: str
    modes: dict[str, bool] = Field(default_factory=dict)
    observations: list[Observation] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)

    @field_validator("text_sha256")
    @classmethod
    def _digest_shape(cls, value: str) -> str:
        if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
            raise ValueError("text_sha256 must be a lowercase hex SHA-256")
        return value

    @model_validator(mode="after")
    def _internally_consistent(self) -> SourceEvidence:
        ids = [item.evidence_id for item in self.evidence]
        if len(ids) != len(set(ids)):
            duplicates = sorted({item for item in ids if ids.count(item) > 1})
            raise ValueError(f"{self.source_id}: duplicate evidence ids {duplicates}")
        known = set(ids)
        unknown = sorted(
            {
                ref
                for observation in self.observations
                for ref in observation.evidence_ids
                if ref not in known
            }
        )
        if unknown:
            raise ValueError(f"{self.source_id}: observations cite unknown evidence {unknown}")
        foreign = sorted(
            {item.source_id for item in self.evidence if item.source_id != self.source_id}
        )
        if foreign:
            raise ValueError(f"{self.source_id}: evidence attributed to other sources {foreign}")
        return self


class UpstreamStage(BaseModel):
    """What produced the Stage 1 output."""

    stage: Literal["stage1"] = "stage1"
    schema_version: str = SCHEMA_VERSION
    prompts: list[PromptProvision] = Field(default_factory=list)
    model: str = ""

    @property
    def prompt_refs(self) -> set[str]:
        return {f"{item.prompt_id}:{item.version}" for item in self.prompts}


class EvidenceManifest(BaseModel):
    """The sealed handoff document: what Stage 2 is allowed to cite, and where it came from."""

    manifest_version: str = MANIFEST_VERSION
    project_id: str
    upstream: UpstreamStage = Field(default_factory=UpstreamStage)
    sources: list[SourceEvidence] = Field(default_factory=list)
    digest: str = ""

    @model_validator(mode="after")
    def _unique_sources_and_digest(self) -> EvidenceManifest:
        ids = [source.source_id for source in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("a manifest holds one entry per source")
        expected = self.compute_digest()
        if self.digest and self.digest != expected:
            raise ValueError(
                "the manifest digest does not match its content; a hand-edited manifest is not evidence"
            )
        if not self.digest:
            object.__setattr__(self, "digest", expected)
        return self

    def _payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"digest"}, exclude_none=True)

    def compute_digest(self) -> str:
        canonical = json.dumps(
            self._payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @property
    def evidence_ids(self) -> set[str]:
        return {item.evidence_id for source in self.sources for item in source.evidence}

    def evidence(self, evidence_id: str) -> EvidenceRef | None:
        for source in self.sources:
            for item in source.evidence:
                if item.evidence_id == evidence_id:
                    return item
        return None

    def source(self, source_id: str) -> SourceEvidence | None:
        return next((item for item in self.sources if item.source_id == source_id), None)

    def counts(self) -> dict[str, int]:
        return {
            "sources": len(self.sources),
            "evidence": len(self.evidence_ids),
            "observations": sum(len(source.observations) for source in self.sources),
            "sources_without_evidence": sum(1 for source in self.sources if not source.evidence),
            "prompts": len(self.upstream.prompts),
        }


def text_digest(text: str) -> str:
    """The digest Stage 1 and Stage 2 must agree on. Whitespace is *not* normalised away."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _source_from_mapping(record: Mapping[str, Any]) -> SourceEvidence:
    """Read one normalised Stage 1 v2 record into a source entry, refusing rather than filling gaps."""
    if "source_id" not in record or "project_id" not in record:
        raise ManifestError("a Stage 1 record needs source_id and project_id")
    if "text" not in record and "text_sha256" not in record:
        raise ManifestError(
            f"{record['source_id']}: the record carries neither text nor text_sha256, so its evidence cannot be sealed"
        )
    digest = str(record.get("text_sha256") or text_digest(str(record.get("text", ""))))
    evidence = [
        EvidenceRef(
            evidence_id=str(item["evidence_id"]),
            kind=str(item.get("kind", "record")),
            locator=str(item.get("locator", "")),
            source_id=str(record["source_id"]),
        )
        for item in record.get("evidence", [])
    ]
    observations = [
        Observation(
            observation_id=str(item["observation_id"]),
            text=str(item.get("text", "")),
            evidence_ids=[str(ref) for ref in item.get("evidence_ids", [])],
        )
        for item in record.get("observations", [])
    ]
    return SourceEvidence(
        source_id=str(record["source_id"]),
        project_id=str(record["project_id"]),
        text_sha256=digest,
        modes={str(key): bool(value) for key, value in dict(record.get("modes", {})).items()},
        observations=observations,
        evidence=evidence,
    )


def build_manifest(
    records: Iterable[Mapping[str, Any]],
    *,
    prompts: Iterable[Mapping[str, Any] | PromptProvision],
    model: str = "",
    project_id: str | None = None,
) -> EvidenceManifest:
    """Seal normalised Stage 1 v2 records into a manifest.

    ``prompts`` is the provenance block of the run — for the accepted Stage 1 v2 set, the tuples returned by
    :func:`laclaugpt_data_analysis.stage1_v2.provenance`. Passing an empty set is allowed but then
    :func:`verify` cannot claim the accepted prompts produced the reading.
    """
    provisions: list[PromptProvision] = []
    for item in prompts:
        if isinstance(item, PromptProvision):
            provisions.append(item)
        else:
            provisions.append(
                PromptProvision(
                    prompt_id=str(item["prompt_id"]),
                    version=str(
                        item["prompt_version"] if "prompt_version" in item else item["version"]
                    ),
                    sha256=str(
                        item["prompt_sha256"] if "prompt_sha256" in item else item["sha256"]
                    ),
                )
            )
    sources = [_source_from_mapping(record) for record in records]
    projects = {source.project_id for source in sources}
    if project_id is None:
        if len(projects) > 1:
            raise ManifestError(f"a manifest holds one project; found {sorted(projects)}")
        project_id = next(iter(projects), "")
    if not project_id:
        raise ManifestError("a manifest needs a project_id")
    foreign = sorted(projects - {project_id})
    if foreign:
        raise ManifestError(f"records from other projects: {foreign}")
    return EvidenceManifest(
        project_id=project_id,
        upstream=UpstreamStage(prompts=provisions, model=model),
        sources=sources,
    )


class Verification(BaseModel):
    """The result of checking Stage 1 output against a manifest."""

    ok: bool
    accepted: list[str] = Field(default_factory=list)
    rejected: list[dict[str, str]] = Field(default_factory=list)
    reason: str = ""

    def require(self) -> Verification:
        if not self.ok:
            raise ManifestError(
                self.reason
                or "; ".join(f"{item['source_id']}: {item['reason']}" for item in self.rejected)
            )
        return self


def verify(
    manifest: EvidenceManifest,
    records: Iterable[Mapping[str, Any]],
    *,
    require_accepted_prompts: set[str] | None = None,
) -> Verification:
    """Check that each record still matches the manifest that sealed it.

    A record is rejected when its source is unknown, when its text digest changed, when it belongs to another
    project, or when the run's prompt set is not the required one. Rejections carry a reason a reviewer can act
    on; they are never silently dropped.
    """
    accepted: list[str] = []
    rejected: list[dict[str, str]] = []
    if require_accepted_prompts:
        missing = require_accepted_prompts - set(manifest.upstream.prompt_refs)
        if missing:
            return Verification(
                ok=False,
                reason=f"the manifest was produced by prompts that are not the accepted set: missing {sorted(missing)}",
            )
    for record in records:
        source_id = str(record.get("source_id", ""))
        sealed = manifest.source(source_id)
        if sealed is None:
            rejected.append({"source_id": source_id, "reason": "not_in_manifest"})
            continue
        if str(record.get("project_id", "")) != manifest.project_id:
            rejected.append({"source_id": source_id, "reason": "project_mismatch"})
            continue
        if "text" in record and text_digest(str(record["text"])) != sealed.text_sha256:
            rejected.append({"source_id": source_id, "reason": "text_changed_since_manifest"})
            continue
        accepted.append(source_id)
    return Verification(
        ok=not rejected,
        accepted=accepted,
        rejected=rejected,
        reason="" if not rejected else f"{len(rejected)} record(s) failed verification",
    )


def assert_citable(manifest: EvidenceManifest, evidence_ids: Iterable[str]) -> None:
    """Refuse a Stage 2 citation of evidence the manifest does not contain."""
    unknown = sorted({item for item in evidence_ids if manifest.evidence(item) is None})
    if unknown:
        raise UntrustedEvidenceError(f"evidence not in the manifest: {unknown}")


class CitationReport(BaseModel):
    """How much of a Stage 2 reading is actually anchored in verified evidence."""

    cited: int
    known: int
    unknown: list[str] = Field(default_factory=list)
    observations_without_evidence: int = 0

    @property
    def ok(self) -> bool:
        return not self.unknown and self.observations_without_evidence == 0


def citation_report(manifest: EvidenceManifest, evidence_ids: Iterable[str]) -> CitationReport:
    """Count citations and name the untrusted ones instead of raising, for a review note."""
    cited = list(evidence_ids)
    known = [item for item in cited if manifest.evidence(item) is not None]
    unknown = sorted({item for item in cited if manifest.evidence(item) is None})
    without = sum(
        1
        for source in manifest.sources
        for observation in source.observations
        if not observation.evidence_ids
    )
    return CitationReport(
        cited=len(cited), known=len(known), unknown=unknown, observations_without_evidence=without
    )


def dump_manifest(manifest: EvidenceManifest, path: str | Path) -> Path:
    """Write the manifest, digest included, as canonical JSON."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = manifest.model_dump(mode="json")
    payload["digest"] = manifest.digest
    destination.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return destination


def load_manifest(path: str | Path) -> EvidenceManifest:
    """Read a manifest and refuse one whose digest no longer matches its content."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        return EvidenceManifest.model_validate(payload)
    except ValueError as error:  # pydantic wraps the digest mismatch in a ValidationError
        raise ManifestError(f"{path}: {error}") from error


__all__ = [
    "CitationReport",
    "EvidenceKind",
    "EvidenceManifest",
    "EvidenceRef",
    "ManifestError",
    "Observation",
    "PromptProvision",
    "SourceEvidence",
    "UntrustedEvidenceError",
    "UpstreamStage",
    "Verification",
    "assert_citable",
    "build_manifest",
    "citation_report",
    "dump_manifest",
    "load_manifest",
    "text_digest",
    "verify",
]
