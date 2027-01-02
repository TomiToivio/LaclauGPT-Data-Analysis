import json
from datetime import datetime, timezone

import pytest

from laclaugpt_data_analysis.llm.base import LLMCallProvenance, LLMResponse
from laclaugpt_data_analysis.project_registry import active_projects, load_project
from laclaugpt_data_analysis.study_extensions import (
    ContextEntry,
    CoreRun,
    QuestionDefinition,
    snapshot,
)
from laclaugpt_data_analysis.study_shadow import run_question, run_relevance

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
CONTEXT = snapshot((), NOW)
CORE = CoreRun(
    source_url="https://example.invalid/item",
    source_revision="r1",
    schema_version="v1",
    codebook_version="v1",
    prompt_hash="p",
    context_hash="c",
    model_fingerprint="m",
    run_id="run1",
)


class Fake:
    def __init__(self, value):
        self.value = value
        self.requests = []

    def chat(self, request):
        self.requests.append(request)
        return LLMResponse(
            json.dumps(self.value),
            LLMCallProvenance("fake", "fake", "fake", "fake", "fake"),
        )


def test_study_status():
    assert load_project("fi27").status == "planned"
    assert load_project("ep24").status == "historical"
    assert [p.id for p in active_projects()] == ["ai26"]


@pytest.mark.parametrize(
    "text,ai,fi",
    [
        ("AI regulation internationally", "yes", "no"),
        ("Asuntopolitiikka vaaleissa", "no", "yes"),
        ("Tekoäly ja työpaikat vaaleissa", "yes", "yes"),
        ("A recipe for bread", "no", "no"),
    ],
)
def test_independent_membership(text, ai, fi):
    for study, verdict in (("ai26", ai), ("fi27", fi)):
        fake = Fake({"verdict": verdict, "evidence_ids": ["e1"], "rationale": "fixture"})
        proposal = run_relevance(
            provider=fake,
            model="fake",
            source_url=CORE.source_url,
            source_revision="r1",
            study_id=study,
            policy_version="v1",
            scope=study,
            context=CONTEXT,
            source_evidence={"e1": text},
            shadow=True,
        )
        assert proposal.verdict == verdict
        assert proposal.study_id == study
        assert fake.requests[0].allow_cloud_fallback is False


def test_pending_media_is_not_negative():
    fake = Fake({})
    proposal = run_relevance(
        provider=fake,
        model="fake",
        source_url=CORE.source_url,
        source_revision="r1",
        study_id="fi27",
        policy_version="v1",
        scope="elections",
        context=CONTEXT,
        source_evidence={"e1": "sparse caption"},
        media_pending=True,
        final=True,
        shadow=True,
    )
    assert proposal.verdict == "not_yet_assessed"
    assert not proposal.final and not fake.requests


def test_context_as_of_and_question_isolation():
    later = datetime(2027, 1, 1, tzinfo=timezone.utc)
    entry = ContextEntry(
        subject_id="actor",
        role="candidate",
        source_locator="synthetic",
        observed_at=later,
        valid_from=later,
        verification="verified",
        text="future affiliation",
    )
    assert not snapshot((entry,), NOW).entries
    question = QuestionDefinition(
        study_id="fi27",
        question_id="housing",
        version="v1",
        wording="Does the quoted speaker discuss housing?",
        stage_id="laclau",
        answer_type="boolean",
    )
    fake = Fake({"answer": True, "evidence_ids": ["e1"]})
    kwargs = dict(
        provider=fake,
        model="fake",
        core=CORE,
        question=question,
        context=CONTEXT,
        source_evidence={"e1": 'Speaker said "housing".'},
        completed_stages={"laclau"},
    )
    with pytest.raises(ValueError, match="shadow"):
        run_question(**kwargs)
    answer, metrics = run_question(**kwargs, shadow=True)
    assert answer.core == CORE and answer.answer is True
    assert metrics["input_characters"] > 0
    assert CORE.reusable_for(CORE.model_copy(update={"run_id": "run2"}))
    assert not CORE.reusable_for(CORE.model_copy(update={"prompt_hash": "different"}))
    fake.value = {"answer": True, "evidence_ids": ["context-only"]}
    with pytest.raises(ValueError, match="source evidence"):
        run_question(**kwargs, shadow=True)
