"""Membership verdicts must be four-state, per study, and never inferred (#653).

The failure this guards against is quiet: a corpus that shrinks because a failed classification
became a "no", or a verdict for one study silently answering for another. These tests fix the
semantics before any of it is connected to a model or a database.

Fixtures reuse the design document's four cases: AI-only, FI-only, Finnish candidate on AI and
employment (both), unrelated (neither).
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.study_membership import (
    MembershipVerdict,
    StudyDefinition,
    StudyMembershipError,
    add_review,
    deferred_media_verdict,
    ensure_schedulable,
    members_of,
    validate_verdict_against_study,
    verdict_state,
)

AI_ONLY = "https://example.test/ai-only"
FI_ONLY = "https://example.test/fi-only"
BOTH = "https://example.test/both"
NEITHER = "https://example.test/neither"


def study(
    study_id: str = "ai26", status: str = "active", policy: str = "rel-v1"
) -> StudyDefinition:
    return StudyDefinition(
        study_id=study_id,
        version="2026-12-01",
        status=status,  # type: ignore[arg-type]
        relevance_policy_version=policy,
        scope="AI discourse / Finnish election politics",
    )


def verdict(
    source: str,
    study_id: str = "ai26",
    value: str = "yes",
    stage: str = "provisional",
    policy: str = "rel-v1",
    evidence: tuple[str, ...] = (),
) -> MembershipVerdict:
    return MembershipVerdict(
        source_url=source,
        study_id=study_id,
        policy_version=policy,
        verdict=value,  # type: ignore[arg-type]
        stage=stage,  # type: ignore[arg-type]
        evidence_ids=evidence,
    )


def test_the_four_states_are_distinct_and_only_yes_is_membership():
    verdicts = [
        verdict(AI_ONLY, value="yes"),
        verdict(FI_ONLY, value="no"),
        verdict(BOTH, value="uncertain"),
    ]

    assert verdict_state(verdicts, AI_ONLY, "ai26") == "yes"
    assert [v.is_member for v in verdicts] == [True, False, False]
    assert members_of(verdicts, "ai26") == {AI_ONLY}


def test_a_missing_verdict_is_not_assessed_never_no():
    assert verdict_state([], AI_ONLY, "ai26") == "not_assessed"
    assert verdict_state([verdict(AI_ONLY)], AI_ONLY, "fi27") == "not_assessed"


def test_a_media_only_record_is_deferred_not_excluded():
    deferred = deferred_media_verdict(BOTH, "ai26", "rel-v1")

    assert deferred.verdict == "not_assessed"
    assert deferred.is_member is False
    assert "deferred" in deferred.rationale


def test_a_verdict_for_one_study_never_answers_for_another():
    verdicts = [verdict(AI_ONLY, study_id="ai26", value="yes")]

    assert verdict_state(verdicts, AI_ONLY, "ai26") == "yes"
    assert verdict_state(verdicts, AI_ONLY, "fi27") == "not_assessed"
    assert members_of(verdicts, "fi27") == set()


def test_a_final_yes_without_evidence_is_refused():
    with pytest.raises(StudyMembershipError, match="needs at least one evidence id"):
        verdict(BOTH, value="yes", stage="final")

    ok = verdict(BOTH, value="yes", stage="final", evidence=("ev-1",))
    assert ok.is_member


def test_a_final_no_needs_no_evidence():
    assert verdict(NEITHER, value="no", stage="final").verdict == "no"


def test_an_unknown_verdict_is_refused():
    with pytest.raises(StudyMembershipError, match="unknown verdict"):
        verdict(AI_ONLY, value="probably")


def test_review_supersedes_without_erasing_the_original():
    original = verdict(BOTH, value="uncertain")
    reviewed = add_review(
        original,
        reviewer="researcher-1",
        verdict_value="yes",
        rationale="the transcript names AI and employment explicitly",
        at="2026-12-01T10:00:00+02:00",
    )

    assert verdict_state([reviewed], BOTH, "ai26") == "yes"
    assert reviewed.current.stage == "final"
    # The machine's original judgement is still readable.
    assert reviewed.verdict == "uncertain"
    assert len(reviewed.reviews) == 1
    assert reviewed.reviews[0].reviewer == "researcher-1"


def test_a_planned_study_cannot_be_scheduled():
    planned = study("fi27", status="planned")

    ensure_schedulable(study("ai26"))
    with pytest.raises(StudyMembershipError, match="only an active study is scheduled"):
        ensure_schedulable(planned)


def test_a_historical_study_cannot_be_scheduled():
    with pytest.raises(StudyMembershipError, match="historical"):
        ensure_schedulable(study("ep24", status="historical"))


def test_a_verdict_under_the_wrong_policy_version_is_refused():
    with pytest.raises(StudyMembershipError, match="re-assess rather than reusing it"):
        validate_verdict_against_study(verdict(AI_ONLY, policy="rel-v0"), study(policy="rel-v1"))


def test_a_verdict_cannot_be_filed_under_another_study():
    with pytest.raises(StudyMembershipError, match="cannot be filed under"):
        validate_verdict_against_study(verdict(AI_ONLY, study_id="ai26"), study("fi27"))


def test_a_study_definition_without_a_relevance_policy_is_refused():
    with pytest.raises(StudyMembershipError, match="no relevance_policy_version"):
        StudyDefinition(study_id="ai26", version="v1", status="active", relevance_policy_version="")


def test_a_study_definition_with_an_unknown_status_is_refused():
    with pytest.raises(StudyMembershipError, match="unknown study status"):
        StudyDefinition(
            study_id="ai26",
            version="v1",
            status="paused",
            relevance_policy_version="rel-v1",  # type: ignore[arg-type]
        )
