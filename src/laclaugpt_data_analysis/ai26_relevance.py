"""AI26 Step 0 decision and durable, revision-keyed exclusion ledger."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from .prompt_library import load_prompt

MODEL = "d3:4b"


def rubric():
    """Load the step-0 relevance rubric prompt (revision-keyed, ``ai26.relevance:v1``)."""
    return load_prompt("ai26.relevance", version="v1")


def decision_key(task):
    """Build the unique lookup key for a relevance decision (project + idempotency + rubric + model)."""
    return {
        "project_id": task.project_id,
        "handoff_key": task.idempotency_key,
        "rubric_sha256": rubric().sha256,
        "model": MODEL,
    }


def classify(record, provider):
    """Run relevance classification on a single record using the step-0 rubric with overlapping text chunks."""
    prompt = rubric()
    source = record.source
    # Only explicit producer-supplied affiliation is used, not assumed from a username.
    context = json.dumps(
        {
            "author": source.author,
            "author_fullname": source.author_fullname,
            "source_type": source.source_type,
            "ai_association": source.extensions.get("ai_association", "unknown"),
            "parent_source_url": source.parent_source_url,
            "quoted_text": str(source.raw_metadata.get("quoted_text") or "")[:400],
            "reply_text": str(source.raw_metadata.get("reply_text") or "")[:400],
            "title": record.content.title,
        },
        ensure_ascii=False,
    )
    # Small overlapping character windows leave space for the rubric and typed API framing.
    # Do not drop the end of a lengthy document. No tokenisation dependency.
    raw = "\n".join(
        filter(
            None,
            [
                record.content.text,
                record.content.title,
                *(t.text for t in record.content.transcripts),
            ],
        )
    )
    pieces = [raw[i : i + 600] for i in range(0, len(raw), 450)] or [""]
    decisions = []
    for piece in pieces:
        state = context[:1200] + "\nPOST EVIDENCE:\n" + piece
        result = provider.choose(state, prompt.text)
        decisions.append(
            {
                **result,
                "state_sha256": hashlib.sha256(state.encode()).hexdigest(),
            }
        )
        if result["label"] == "relevant":
            break
    selected = decisions[-1]
    return {
        "label": selected["label"],
        "probabilities": selected["probabilities"],
        "confidence": selected["probabilities"].get(selected["label"], 0.0),
        "consistent": all(
            d["probabilities"].get(d["label"], 0.0) == max(d["probabilities"].values(), default=0.0)
            for d in decisions
        ),
        "needs_review": any(
            d["probabilities"].get(d["label"], 0.0) < 0.60
            or d["probabilities"].get(d["label"], 0.0)
            != max(d["probabilities"].values(), default=0.0)
            for d in decisions
        ),
        "chunks": decisions,
        "model": MODEL,
        **prompt.provenance(),
        "rendered_prompt_sha256": prompt.sha256,
        "decided_at": datetime.now(UTC),
        "processing_status": "eligible" if selected["label"] == "relevant" else "skipped",
    }


class RelevanceLedger:
    """Analysis-owned sidecar: raw Collection records remain unchanged."""

    def __init__(self, collection):
        self.collection = collection
        collection.create_index(
            [("project_id", 1), ("handoff_key", 1), ("rubric_sha256", 1), ("model", 1)],
            unique=True,
        )

    def get(self, task):
        """Look up a previously stored relevance decision by task identity."""
        return self.collection.find_one(decision_key(task))

    def excluded(self, task):
        """Return ``True`` if the stored decision marks the task as non-relevant."""
        row = self.get(task)
        return bool(row and row["label"] == "non_relevant")

    def decide(self, task, record, provider):
        """Compute relevance for a task (idempotent via ``$setOnInsert`` upsert)."""
        key = decision_key(task)
        saved = self.get(task)
        if saved is not None:
            return saved
        decision = classify(record, provider)
        from pymongo.errors import DuplicateKeyError

        try:
            self.collection.update_one(
                key,
                {"$setOnInsert": {**key, **decision, "source_url": task.record_ref}},
                upsert=True,
            )
        except DuplicateKeyError:
            pass
        saved = self.get(task)
        if saved is None:
            raise RuntimeError("Step 0 decision was not persisted")
        return saved
