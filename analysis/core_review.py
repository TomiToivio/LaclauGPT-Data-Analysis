"""Opt-in, private review of one source. No provider, database or scheduler defaults."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from hashlib import file_digest, sha256

from discourse_theory.step_1_discourse_theory import (
    NARRATIVE_SYSTEM_PROMPT,
    Evidence,
    InputRecord,
    analyse_narrative,
)

from analysis.core_output import bind_checkpoint, system_prompt
from analysis.phase_1.social_semiotics import Phase1Store, SourceItem, run_phase_1
from analysis.review_projection import SYSTEM_PROMPT, StructuredProjection, postprocess
from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.ontology import attach_core, project

VERSION = "core-review/2"
TERMS = "2ec0692967ee26998cc039062ca0015bf73858abdd257df4cd0b36d8cea5ab6e"


def digest(value):
    return sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def versions():
    return dict(
        stage1=sha256(system_prompt("multimodality").encode()).hexdigest(),
        narrative=sha256(NARRATIVE_SYSTEM_PROMPT.encode()).hexdigest(),
        extraction=sha256(SYSTEM_PROMPT.encode()).hexdigest(),
        schema=digest(StructuredProjection.model_json_schema()),
        terms=TERMS,
    )


def describe(item, source_url, workdir, model, analyze, extract_transcript=None):
    """Reuse the structured runner. Each observation refers to a frozen item, never a guessed frame."""
    inputs = {**item.model_dump(), "source_url": source_url}
    for key in ("image_path", "video_path"):
        if inputs[key]:
            with open(inputs[key], "rb") as stream:
                inputs[key + "_sha256"] = file_digest(stream, "sha256").hexdigest()
    revision = digest(inputs)
    workdir.mkdir(parents=True, exist_ok=True)
    store = Phase1Store(workdir / "review.sqlite3")
    bind_checkpoint(store.path, "multimodality", {**inputs, "model": model})
    result = run_phase_1(
        item, store, analyze=analyze, structured=True, extract_transcript=extract_transcript
    )
    if result.failed or not result.analysis:
        raise ValueError("Stage 1 failed or missing evidence")
    stage = result.step("social_semiotics").output
    units = []

    def add(key, text, locator, kind="stage1_observation"):
        if text.strip():
            units.append(
                Evidence(
                    id=key,
                    source_id=item.source_id,
                    kind=kind,
                    text=text,
                    locator=f"{revision}#{locator}",
                )
            )

    for name in ("title", "text"):
        value = getattr(item, name)
        add(name, value, f"{name}:0-{len(value)}", "source_text")
    add(
        "transcript",
        result.step("preprocess").output.get("transcript", ""),
        "preprocess/transcript",
    )
    for step in ("multimodal_analysis", "video_analysis"):
        output = result.step(step)
        if output and output.done:
            add(step, output.output.get("description", ""), step + "/description")
    if not units:
        raise ValueError("No underlying source units")
    add("description", stage["analysis"], "multimodality/analysis")
    for name, values in stage["structured"].items():
        if name != "limitations":
            for index, value in enumerate(values):
                add(f"{name}-{index}", value, f"multimodality/structured/{name}/{index}")
    return stage, result.modes, revision, InputRecord(source_id=item.source_id, evidence=units)


def review(
    item,
    *,
    source_url,
    workdir,
    model,
    analyze,
    chat,
    local_only=False,
    context_enabled=False,
    context_allowed=False,
    snapshot=None,
    snapshot_hash=None,
    resolver=None,
    registry_revision=None,
    mentions=(),
    legacy=None,
    extract_transcript=None,
):
    """Host supplies trusted local adapters and policy separately from untrusted source data."""
    if local_only is not True or not callable(chat) or not callable(analyze):
        raise PermissionError("Requires approved local inference adapters")
    item = SourceItem.model_validate(item)
    if not source_url.strip() or not model.strip():
        raise ValueError("Missing canonical URL or model revision")
    if resolver is not None and not registry_revision:
        raise ValueError("Pin the shared alias registry")
    enabled = context_enabled is True
    allowed = context_allowed is True
    context = []
    if enabled and allowed and snapshot is not None:
        if (
            digest(snapshot) != snapshot_hash
            or snapshot["project_id"] != item.project_id
            or snapshot["source_id"] != item.source_id
        ):
            raise ValueError("Mismatched context snapshot")
        context = [Evidence.model_validate(row) for row in snapshot["items"]]
        if len(context) > 5 or any(
            e.kind != "context" or not re.fullmatch(r"ctx-[\w-]+", e.id) or len(e.text) > 2000
            for e in context
        ):
            raise ValueError("Invalid context snapshot")

    stage, modes, revision, record = describe(
        item, source_url, workdir, model, analyze, extract_transcript
    )
    view = attach_core(
        project(
            {**item.model_dump(), "source_url": source_url},
            ep24=item.project_id.casefold() == "ep24",
        ),
        multimodality=stage,
    )

    def narrative_chat(**kwargs):
        messages = kwargs["messages"]
        payload = json.loads(messages[-1]["content"])
        payload["coverage"] = {
            "modes": modes,
            "language": item.language,
            "limitations": stage["structured"]["limitations"],
        }
        messages[-1]["content"] = json.dumps(payload, ensure_ascii=False)
        return chat(**kwargs)

    memo = analyse_narrative(
        record,
        model,
        chat=narrative_chat,
        context_lookup=lambda _: context,
        context_enabled=enabled,
        context_authorized=allowed,
    )
    cited = set(re.findall(r"\[([^\[\]]+)\]", memo["narrative"]))
    primary = {e.id for e in record.evidence}
    if not cited & primary or cited - primary - {e.id for e in context}:
        raise ValueError("Missing or unknown source citation")
    # Keep background out of the extractor's evidence pool.
    bundle = postprocess({**memo, "evidence": record.model_dump()["evidence"]}, model, chat=chat)
    raw_ids = {"title", "text", "transcript", "multimodal_analysis", "video_analysis"}
    claims = bundle["structured"]
    for claim in [
        *claims["nodes"],
        *claims["relations"],
        *claims["signifier_roles"],
        *claims["demand_assessments"],
        claims["populist_logic"],
        claims,
    ]:
        for name, ids in claim.items():
            if name.endswith("evidence_ids") and ids and not raw_ids.intersection(ids):
                raise ValueError("Derived descriptions alone cannot support claims")

    if resolver is not None:
        for mention in mentions:
            if not mention.strip() or not any(
                mention in e.text for e in record.evidence if e.kind == "source_text"
            ):
                raise ValueError("Unanchored entity mention")
            resolution = resolver.resolve(mention, scope=item.project_id)
            bundle["entity_link_candidates"].append(
                {"surface": mention, "resolution": resolution.as_dict()}
            )
    bundle.update(
        version=VERSION,
        hashes=versions(),
        source_revision=revision,
        evidence_modes=modes,
        context=[e.model_dump() for e in context],
        context_hash=snapshot_hash if enabled and allowed and snapshot is not None else None,
        registry_revision=registry_revision,
        source_view=view,
        narrative_hash=digest(memo["narrative"]),
    )
    objects = {"demands": [], "signifiers": []}
    for node in claims["nodes"]:
        if node["kind"] not in ("demand", "signifier"):
            continue
        key = node["id"]
        metadata = {"hegemonic_candidate": claims["hegemonic_candidate"] == key}
        if node["kind"] == "demand":
            metadata["assessment"] = next(
                d for d in claims["demand_assessments"] if d["demand_id"] == key
            )
        else:
            metadata["signifier_roles"] = [
                r for r in claims["signifier_roles"] if r["node_id"] == key
            ]
        objects[node["kind"] + "s"].append(
            dict(
                object_id=key,
                label=node["label"],
                kind=node["kind"],
                description=node["interpretation"],
                evidence_ids=node["evidence_ids"],
                metadata=metadata,
            )
        )
    canonical = CanonicalRecord(
        evidence=[
            dict(evidence_id=e.id, kind=e.kind, source_url=source_url, ref=e.locator, quote=e.text)
            for e in record.evidence
        ],
        source_url=source_url,
        source_native_ids={"project_id": item.project_id, "source_id": item.source_id},
        content={"text": item.text, "title": item.title, "language": item.language},
        review={"status": "PROVISIONAL"},
        human_readable={
            "summary": stage["analysis"],
            "markdown": memo["narrative"],
            "sections": {"multimodality": stage["analysis"], "discourse_theory": memo["narrative"]},
        },
        analysis={
            **objects,
            "status": "complete",
            "summary": memo["narrative"],
            "plugin_results": {"core_review": bundle},
        },
        legacy=legacy or {},
    )
    payload = canonical.canonical_dict()
    return {"_id": digest(payload), "record": payload}


def checked(document):
    payload = document["record"]
    if digest(payload) != document["_id"]:
        raise ValueError("Revision changed")
    return payload["analysis"]["plugin_results"]["core_review"]


def save_private(collection, document):
    """Insert once into a caller-provided private review collection. No updates to existing findings."""
    checked(document)
    return collection.update_one({"_id": document["_id"]}, {"$setOnInsert": document}, upsert=True)


def graph(document):
    bundle = checked(document)
    data = deepcopy(bundle["structured"])
    prefix = document["_id"] + "/"
    for node in data["nodes"]:
        node["id"] = prefix + node["id"]
    for edge in data["relations"]:
        for key in ("source", "target"):
            edge[key] = prefix + edge[key]
    for role in data["signifier_roles"]:
        role["node_id"] = prefix + role["node_id"]
    for assessment in data["demand_assessments"]:
        assessment["demand_id"] = prefix + assessment["demand_id"]
    logic = data["populist_logic"]
    logic["demand_ids"] = [prefix + key for key in logic["demand_ids"]]
    for key in ("people_id", "frontier_id"):
        if logic[key] is not None:
            logic[key] = prefix + logic[key]
    if data["hegemonic_candidate"] is not None:
        data["hegemonic_candidate"] = prefix + data["hegemonic_candidate"]
    return {
        "claims": {k: v for k, v in data.items() if k not in ("nodes", "relations")},
        "run": document["_id"],
        "nodes": data["nodes"],
        "edges": data["relations"],
        "evidence": deepcopy(bundle["evidence"]),
        "status": bundle["review_status"],
    }


def dataframe(documents):
    """Private, one revision per row. Nested fields stay lossless."""
    import pandas as pd

    rows = []
    for doc in documents:
        bundle = checked(doc)
        rows.append(
            {
                "revision": doc["_id"],
                "source_url": doc["record"]["source_url"],
                "description": bundle["source_view"]["multimodality"]["analysis"],
                "narrative": bundle["narrative"],
                "review_status": bundle["review_status"],
                "canonical_json": json.dumps(doc["record"], ensure_ascii=False, allow_nan=False),
            }
        )
    return pd.DataFrame(rows)
