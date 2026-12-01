"""Study membership: four verdict states, per study, never inferred (#653).

LaclauGPT runs several projects over one corpus (#140). A record's membership of a project is a
*research judgement* with evidence behind it, not a property that follows from keywords, arena,
party or another project's verdict. This module defines that judgement and the rules that keep it
honest. It is pure logic: no model calls, no database writes, nothing scheduled.

The four states exist because the two obvious ones are not enough:

* ``yes``            — substantive relevance under the study's own policy
* ``no``             — assessed and rejected
* ``uncertain``      — assessed, genuinely ambiguous; a reviewer must decide
* ``not_assessed``   — nobody has looked, or the item has no text yet (a media-only record)

**Missing is not negative.** ``not_assessed`` is the default for legacy records, and a failed
classification is never turned into ``no`` — that is how a corpus quietly shrinks along whatever
happened to be flaky.

Two further rules:

* **Verdicts are per study and versioned.** A verdict for AI26 says nothing about FI27, and a
  verdict under policy v1 is not silently reused under v2.
* **Review supersedes, it does not overwrite.** A human decision appends a review event; the
  previous verdict stays readable, because the disagreement is itself data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Literal, Sequence

Verdict = Literal["yes", "no", "uncertain", "not_assessed"]
Stage = Literal["provisional", "final"]
StudyStatus = Literal["active", "planned", "historical"]

VERDICTS: tuple[str, ...] = ("yes", "no", "uncertain", "not_assessed")
STAGES: tuple[str, ...] = ("provisional", "final")
STATUSES: tuple[str, ...] = ("active", "planned", "historical")

#: A verdict is evidence for membership only when it is ``yes``.
MEMBER_VERDICTS: frozenset[str] = frozenset({"yes"})


class StudyMembershipError(ValueError):
    """A verdict or study definition is malformed, or a rule would be violated."""


@dataclass(frozen=True)
class StudyDefinition:
    """Everything that has to be versioned for a membership verdict to be reproducible."""

    study_id: str
    version: str
    status: StudyStatus
    relevance_policy_version: str
    scope: str = ""
    family_id: str | None = None
    question_set_version: str | None = None
    codebook_version: str | None = None
    context_policy_version: str | None = None

    def __post_init__(self) -> None:
        if not self.study_id.strip():
            raise StudyMembershipError("study_id is required")
        if self.status not in STATUSES:
            raise StudyMembershipError(f"unknown study status: {self.status!r}")
        if not self.relevance_policy_version.strip():
            raise StudyMembershipError(
                f"study {self.study_id!r} has no relevance_policy_version; a verdict without a "
                "policy version cannot be re-checked"
            )

    @property
    def schedulable(self) -> bool:
        """Only an active study may be scheduled. Planned is declared, historical is frozen."""
        return self.status == "active"


@dataclass(frozen=True)
class ReviewEvent:
    """A human decision that supersedes a verdict without destroying it."""

    reviewer: str
    verdict: Verdict
    rationale: str
    at: str  # ISO-8601; a string keeps this module free of clock concerns


@dataclass(frozen=True)
class MembershipVerdict:
    """One study's judgement about one source, with the evidence and provenance behind it."""

    source_url: str
    study_id: str
    policy_version: str
    verdict: Verdict
    stage: Stage = "provisional"
    evidence_ids: tuple[str, ...] = ()
    rationale: str = ""
    classifier: str = ""
    context_snapshot_id: str | None = None
    reviews: tuple[ReviewEvent, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.source_url.strip():
            raise StudyMembershipError("source_url is required")
        if not self.study_id.strip():
            raise StudyMembershipError("study_id is required")
        if self.verdict not in VERDICTS:
            raise StudyMembershipError(f"unknown verdict: {self.verdict!r}")
        if self.stage not in STAGES:
            raise StudyMembershipError(f"unknown stage: {self.stage!r}")
        if (
            self.verdict in MEMBER_VERDICTS
            and self.stage == "final"
            and not self.evidence_ids
            and not self.reviews
        ):
            # A final "yes" with no evidence is an assertion, not a finding. A provisional one may
            # legitimately precede evidence extraction (a sparse caption, a deferred media item).
            raise StudyMembershipError(
                f"final 'yes' for {self.source_url} needs at least one evidence id"
            )

    @property
    def is_member(self) -> bool:
        return self.verdict in MEMBER_VERDICTS

    @property
    def current(self) -> "MembershipVerdict":
        """The verdict after applying its own review history (the newest review wins)."""
        if not self.reviews:
            return self
        latest = self.reviews[-1]
        return MembershipVerdict(
            source_url=self.source_url,
            study_id=self.study_id,
            policy_version=self.policy_version,
            verdict=latest.verdict,
            stage="final",
            evidence_ids=self.evidence_ids,
            rationale=latest.rationale,
            classifier=self.classifier,
            context_snapshot_id=self.context_snapshot_id,
            reviews=self.reviews,
        )


def verdict_state(verdicts: Sequence[MembershipVerdict], source_url: str, study_id: str) -> str:
    """The four-state answer for one source and one study.

    Takes the source explicitly: a flat list of verdicts spans many sources, and picking "the last
    one" would answer about whichever record happened to be appended last.

    ``not_assessed`` when there is no verdict at all — including the common legacy case, and the
    media-only case where the text does not exist yet. It is never reported as ``no``.
    """
    matching = [
        verdict.current
        for verdict in verdicts
        if verdict.study_id == study_id and verdict.source_url == source_url
    ]
    if not matching:
        return "not_assessed"
    return matching[-1].verdict


def members_of(verdicts: Iterable[MembershipVerdict], study_id: str) -> set[str]:
    """Source URLs that are members of ``study_id`` — ``yes`` only, reviews applied."""
    return {
        verdict.source_url
        for verdict in verdicts
        if verdict.study_id == study_id and verdict.current.is_member
    }


def ensure_schedulable(definition: StudyDefinition) -> None:
    """Refuse to schedule a study that is planned or historical."""
    if not definition.schedulable:
        raise StudyMembershipError(
            f"study {definition.study_id!r} is {definition.status!r}; only an active study is scheduled"
        )


def validate_verdict_against_study(verdict: MembershipVerdict, definition: StudyDefinition) -> None:
    """A verdict must belong to a schedulable study and to a known policy version."""
    if verdict.study_id != definition.study_id:
        raise StudyMembershipError(
            f"verdict for {verdict.study_id!r} cannot be filed under {definition.study_id!r}"
        )
    ensure_schedulable(definition)
    if verdict.policy_version != definition.relevance_policy_version:
        raise StudyMembershipError(
            f"verdict uses policy {verdict.policy_version!r}, study expects "
            f"{definition.relevance_policy_version!r}; re-assess rather than reusing it"
        )


def add_review(
    verdict: MembershipVerdict, *, reviewer: str, verdict_value: Verdict, rationale: str, at: str
) -> MembershipVerdict:
    """Append a review event. The old verdict remains in the history, readable."""
    if verdict_value not in VERDICTS:
        raise StudyMembershipError(f"unknown review verdict: {verdict_value!r}")
    if not reviewer.strip():
        raise StudyMembershipError("a review needs a reviewer")
    event = ReviewEvent(reviewer=reviewer, verdict=verdict_value, rationale=rationale, at=at)
    return MembershipVerdict(
        source_url=verdict.source_url,
        study_id=verdict.study_id,
        policy_version=verdict.policy_version,
        verdict=verdict.verdict,
        stage=verdict.stage,
        evidence_ids=verdict.evidence_ids,
        rationale=verdict.rationale,
        classifier=verdict.classifier,
        context_snapshot_id=verdict.context_snapshot_id,
        reviews=(*verdict.reviews, event),
    )


def deferred_media_verdict(
    source_url: str, study_id: str, policy_version: str
) -> MembershipVerdict:
    """A media-only item with no usable text yet is ``not_assessed``, not ``no``."""
    return MembershipVerdict(
        source_url=source_url,
        study_id=study_id,
        policy_version=policy_version,
        verdict="not_assessed",
        stage="provisional",
        rationale="media-only record: no usable text yet; final relevance deferred",
    )
