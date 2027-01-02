"""Explicit shadow-only provider boundary for project question extensions."""

from __future__ import annotations

import hashlib
import json
from importlib import resources
from time import perf_counter

from pydantic import BaseModel, ConfigDict

from .llm.base import ChatRequest, LLMProvider
from .project_registry import load_project
from .prompt_library import load_prompt
from .study_extensions import (
    ContextSnapshot,
    CoreRun,
    Provenance,
    QuestionAnswer,
    QuestionDefinition,
    RelevanceProposal,
    Verdict,
    check_evidence,
    fingerprint,
)


class Candidate(BaseModel):
    """Shadow-run candidate for a project question: raw response plus metadata."""
    model_config = ConfigDict(extra="forbid")
    answer: str | bool | None
    evidence_ids: tuple[str, ...] = ()
    uncertainty: str = ""


def run_question(
    *,
    provider: LLMProvider,
    model: str,
    core: CoreRun,
    question: QuestionDefinition,
    context: ContextSnapshot,
    source_evidence: dict[str, str],
    completed_stages: set[str],
    shadow: bool = False,
) -> tuple[QuestionAnswer, dict[str, float | int]]:
    """Run a single project question through the LLM in shadow mode, returning candidates."""
    if not shadow:
        raise ValueError("study extensions require explicit shadow opt-in")
    load_project(question.study_id)
    registry = json.loads(
        resources.files("laclaugpt_data_analysis").joinpath("stages/registry.json").read_text()
    )
    stages = {
        stage["id"] for key in ("canonical_stages", "phase_2_stages") for stage in registry[key]
    }
    if question.stage_id not in stages or question.stage_id not in completed_stages:
        raise ValueError("question requires a completed registered core stage")
    prompt = load_prompt("studies.extension", version="v1")
    user = json.dumps(
        {
            "question": question.model_dump(mode="json"),
            "source_evidence": source_evidence,
            "untrusted_context": context.model_dump(mode="json"),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    started = perf_counter()
    response = provider.chat(
        ChatRequest(
            model=model,
            system=prompt.text,
            user=user,
            schema=Candidate.model_json_schema(),
            allow_cloud_fallback=False,
        )
    )
    elapsed = perf_counter() - started
    if response.truncated:
        raise ValueError("truncated study extension response")
    candidate = Candidate.model_validate_json(response.content)
    check_evidence(candidate.evidence_ids, source_evidence)
    answer = QuestionAnswer(
        core=core,
        question=question,
        context_snapshot_id=fingerprint(context),
        **candidate.model_dump(),
        provenance=Provenance(
            provider=response.provenance.actual_mode,
            model=response.provenance.actual_model,
            prompt_id=prompt.id,
            prompt_version=prompt.version,
            prompt_hash=prompt.sha256,
            rendered_prompt_hash=hashlib.sha256(
                json.dumps([prompt.text, user], ensure_ascii=False).encode()
            ).hexdigest(),
        ),
    )
    return answer, {
        "elapsed_seconds": elapsed,
        "input_characters": len(prompt.text) + len(user),
        "output_characters": len(response.content),
        "provider_attempts": response.provenance.attempts,
    }


class RelevanceCandidate(BaseModel):
    """Relevance verdict from shadow-run: a binary decision with evidence and rationale."""
    model_config = ConfigDict(extra="forbid")
    verdict: Verdict
    evidence_ids: tuple[str, ...] = ()
    rationale: str


def run_relevance(
    *,
    provider: LLMProvider,
    model: str,
    source_url: str,
    source_revision: str,
    study_id: str,
    policy_version: str,
    scope: str,
    context: ContextSnapshot,
    source_evidence: dict[str, str],
    media_pending: bool = False,
    final: bool = False,
    shadow: bool = False,
) -> RelevanceProposal:
    """Run relevance classification for a source URL in shadow mode with no side-effects."""
    if not shadow:
        raise ValueError("study extensions require explicit shadow opt-in")
    load_project(study_id)
    if not scope.strip():
        raise ValueError("an explicit study relevance rubric is required")
    base = dict(
        source_url=source_url,
        source_revision=source_revision,
        study_id=study_id,
        policy_version=policy_version,
        context_snapshot_id=fingerprint(context),
    )
    if media_pending or not any(text.strip() for text in source_evidence.values()):
        return RelevanceProposal(
            **base,
            verdict="not_yet_assessed",
            rationale="Source evidence pending",
        )
    prompt = load_prompt("studies.relevance", version="v1")
    user = json.dumps(
        {
            "study_scope": scope,
            "source_evidence": source_evidence,
            "untrusted_context": context.model_dump(mode="json"),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    response = provider.chat(
        ChatRequest(
            model=model,
            system=prompt.text,
            user=user,
            schema=RelevanceCandidate.model_json_schema(),
            allow_cloud_fallback=False,
        )
    )
    if response.truncated:
        raise ValueError("truncated study relevance response")
    candidate = RelevanceCandidate.model_validate_json(response.content)
    check_evidence(candidate.evidence_ids, source_evidence)
    return RelevanceProposal(
        **base,
        **candidate.model_dump(),
        final=final,
        provenance=Provenance(
            provider=response.provenance.actual_mode,
            model=response.provenance.actual_model,
            prompt_id=prompt.id,
            prompt_version=prompt.version,
            prompt_hash=prompt.sha256,
            rendered_prompt_hash=hashlib.sha256(
                json.dumps([prompt.text, user], ensure_ascii=False).encode()
            ).hexdigest(),
        ),
    )
