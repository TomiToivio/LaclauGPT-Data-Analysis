"""Inactive, reviewable post-sampling candidate; never modifies canonical records.

No live caller: activate only after the Finnish sample, with a frozen reviewed
keyword file, account registry, decision provider and recorded policy revision.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from .llm.decision import OllamaDecisionProvider
from .prompt_library import load_prompt


def _tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


def _match(text: str, keywords: Sequence[str]) -> bool:
    tokens = _tokens(text)
    for term in keywords:
        words = _tokens(term)
        if not words:
            continue
        for start in range(len(tokens) - len(words) + 1):
            segment = tokens[start : start + len(words)]
            if segment[:-1] != words[:-1]:
                continue
            if (
                segment[-1].startswith(words[-1])
                if term.endswith("*")
                else segment[-1] == words[-1]
            ):
                return True
    return False


def evidence(record: Mapping[str, Any]) -> str:
    """Use source-provided text fields, not arbitrary raw JSON or identifiers."""
    content = record.get("content") or {}
    source = record.get("source") or {}
    metadata = source.get("raw_metadata") or {}
    fields = [
        content.get("title"),
        content.get("text"),
        content.get("description"),
        source.get("author"),
        source.get("author_fullname"),
        source.get("description"),
        metadata.get("description"),
        metadata.get("title"),
        metadata.get("username"),
        metadata.get("hashtags"),
        metadata.get("quoted_text"),
        metadata.get("reply_text"),
        metadata.get("link_excerpt"),
    ]
    fields.extend(t.get("text") for t in content.get("transcripts", []) if isinstance(t, Mapping))
    return "\n".join(
        " ".join(str(item) for item in value) if isinstance(value, list) else str(value)
        for value in fields
        if value
    )


def candidate(
    record: Mapping[str, Any],
    keywords: Mapping[str, Sequence[str]],
    approved: Mapping[tuple[str, str], Mapping[str, Any]],
    *,
    mainstream_news: bool = False,
) -> dict[str, Any]:
    """Account membership is explicit and exact; absence is a sampling default only."""
    source = record.get("source") or {}
    content = record.get("content") or {}
    account = (str(source.get("platform") or ""), str(source.get("author") or ""))
    entry = approved.get(account)
    arena = entry.get("arena") if entry else "grassroots"
    if arena not in {"elites", "parliamentary", "grassroots"}:
        raise ValueError("unapproved arena identifier")
    # Role evidence is distinct from membership; an approved group is not every member.
    public_role = bool(entry and entry.get("public_role_verified") is True)
    result = {
        "arena": arena,
        "arena_basis": "approved_account" if entry else "unlisted_sampling_default",
        "privacy_review_required": not public_role,
        "public_role_verified": public_role,
        "decision": "pending_review",
        "reason": "unknown_language",
    }
    if public_role and entry:
        for field in ("party_affiliation", "ai_ideology"):
            if entry.get(field) and entry.get(field + "_evidence"):
                result[field] = entry[field]
                result[field + "_evidence"] = entry[field + "_evidence"]
    if entry and not mainstream_news:
        return {**result, "decision": "relevant", "reason": "approved_account"}
    language = str(content.get("language") or source.get("language") or "").lower()
    language = language.split("-")[0]
    if language not in {"fi", "en"}:
        return result
    if _match(evidence(record), keywords.get(language, ())):
        return {**result, "decision": "relevant", "reason": "keyword_match"}
    return {**result, "decision": "pending_model", "reason": "keyword_miss"}


def model_candidate(
    record: Mapping[str, Any],
    result: Mapping[str, Any],
    provider: Any,
    *,
    cloud_authorized: bool = False,
) -> dict:
    """The caller supplies a local provider; restricted/cloud input is never implicit."""
    if result["decision"] != "pending_model":
        return dict(result)
    if getattr(provider, "cloud", False) and (
        not cloud_authorized or not result["public_role_verified"]
    ):
        return {**result, "decision": "pending_review", "reason": "cloud_privacy_guard"}
    prompt = load_prompt("ai26.relevance", version="v2")
    try:
        # Keep language visible and read all evidence in bounded overlapping windows.
        language = (record.get("content") or {}).get("language") or (
            record.get("source") or {}
        ).get("language")
        text = evidence(record)
        pieces = [text[i : i + 1800] for i in range(0, len(text), 1500)] or [""]
        decisions = []
        for piece in pieces:
            selected = provider.choose(f"Language: {language}\n{piece}", prompt.text)
            if selected["label"] not in {"relevant", "non_relevant"}:
                raise ValueError("unknown decision")
            decisions.append(selected)
            if selected["label"] == "relevant":
                break
        last = decisions[-1]
        uncertain = any(d["probabilities"].get(d["label"], 0) < 0.60 for d in decisions)
        return {
            **result,
            "decision": "pending_review" if uncertain else last["label"],
            "reason": "model_uncertain" if uncertain else "decision_model",
            "model": getattr(provider, "model", "unknown"),
            **prompt.provenance(),
            "probabilities": last["probabilities"],
        }
    except Exception:
        return {**result, "decision": "pending_review", "reason": "model_unavailable"}


def decision_provider(
    machine: str, host: str, *, allow_cloud: bool = False
) -> OllamaDecisionProvider:
    """Explicit, inactive factory for the post-sample candidate."""
    models = {"noopunk": "clef:cloud", "laskin": "d3:4b", "roihu": "d3:4b"}
    if machine not in models:
        raise ValueError("unknown decision-model host")
    return OllamaDecisionProvider(
        host,
        model=models[machine],
        allow_cloud=allow_cloud,
        criteria={
            "relevant": "Finnish AI or political discourse, or English AI discourse",
            "non_relevant": "No qualifying discourse under the supplied language rule",
        },
    )
