"""Demand roles and satisfaction for Phase 2 (#925, #935, under #929/#905).

The locked Stage 2 model has one kind, `demand`, and no way to say two things the theory depends on:

1. **Scope** — did the demand remain isolated (a *democratic demand* in Laclau's technical sense), or did it
   enter an equivalential chain and become part of a popular subject? A list of ids on the populist-logic
   record is *membership*, not a property of the demand: a demand can leave a chain, and the record then
   cannot say it ever had one.
2. **Satisfaction** — was the request met, refused, or is nothing recorded? The theory does not say "unmet
   demands become populist"; an unmet demand that stays isolated is still a democratic demand. Treating
   silence as dissatisfaction is the single most attractive wrong inference here.

This module is additive and default-off. It changes no prompt, no locked step and no existing field; it gives
those two questions a place to be answered with evidence, and a place to be answered "not established".

Three rules are encoded rather than documented, because each is the failure mode the issues describe:

- **Co-occurrence is not articulation.** Several demands in one document, or a single equivalence edge, do not
  establish a popular scope; they are reported as `undetermined` with the reason.
- **A speaker's claim about the response is not the response.** `Satisfaction.source` is `observed` or
  `claimed`, and a claimed satisfaction is not evidence that the demand was met.
- **Abstention is a value.** `not_established` is a verdict, not an empty field.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class DemandScope(StrEnum):
    """Whether a demand stands alone or belongs to a popular subject."""

    DEMOCRATIC = "democratic"  # isolated demand, in Laclau's technical sense — satisfied or not
    POPULAR = "popular"  # equivalentially articulated with others into a broader subject
    UNDETERMINED = "undetermined"  # the evidence does not settle it


class Satisfaction(StrEnum):
    """The response to a demand, as a separate question from its scope."""

    MET = "met"
    REFUSED = "refused"
    PARTIAL = "partial"
    PENDING = "pending"
    NOT_ESTABLISHED = "not_established"


class SatisfactionSource(StrEnum):
    """Who says the demand was answered."""

    OBSERVED = "observed"  # a response visible in the material
    CLAIMED = "claimed"  # a speaker asserts it; not evidence that it happened


class EvidenceSpan(BaseModel):
    """One span of source text that supports a claim, addressed into the record."""

    record_id: str = Field(min_length=1)
    locator: str = Field(
        min_length=1, description="character offsets or a quoted excerpt reference"
    )
    quote: str = Field(min_length=1)


class ChainEvidence(BaseModel):
    """The evidence for treating a demand as part of a popular subject.

    A chain is established by explicit links between *different* demands, each cited: a shared addressee, a
    stated equivalence, a common blockage. Counting demands or noticing that they occur together is not a
    chain.
    """

    linked_demand_ids: list[str] = Field(default_factory=list)
    links: list[str] = Field(
        default_factory=list,
        description="one citation per link, e.g. 'demand A and demand B are opposed to the same opponent, span …'",
    )

    @model_validator(mode="after")
    def _links_match_demands(self) -> ChainEvidence:
        if len(self.linked_demand_ids) < 2 and self.links:
            raise ValueError("a chain needs at least two distinct demands")
        return self


class DemandAssertion(BaseModel):
    """One demand, with its scope and satisfaction settled by evidence or explicitly not settled."""

    demand_id: str = Field(min_length=1)
    label: str = Field(min_length=1, description="the demand as stated, in the source language")
    addressee: str | None = Field(
        default=None, description="who is asked; unknown stays None, never guessed"
    )
    window_start: date | None = None
    window_end: date | None = None

    scope: DemandScope = DemandScope.UNDETERMINED
    scope_evidence: list[EvidenceSpan] = Field(default_factory=list)
    chain: ChainEvidence | None = None
    scope_reason: str = Field(
        default="",
        description="why the scope is what it is; required when the scope is undetermined",
    )

    satisfaction: Satisfaction = Satisfaction.NOT_ESTABLISHED
    satisfaction_source: SatisfactionSource | None = None
    satisfaction_evidence: list[EvidenceSpan] = Field(default_factory=list)
    satisfaction_reason: str = ""

    review_status: str = Field(default="provisional", pattern="^(provisional|reviewed|rejected)$")
    notes: str = ""

    @model_validator(mode="after")
    def _claims_need_evidence_and_reasons(self) -> DemandAssertion:
        if self.scope is DemandScope.POPULAR:
            if not self.chain or len(self.chain.linked_demand_ids) < 2:
                # The specific error the issues warn about: a lone demand or a single edge called popular.
                raise ValueError(
                    "a popular scope requires a chain of at least two distinct demands with cited links; "
                    "a single equivalence edge or a co-occurrence is not a chain"
                )
        if self.scope is DemandScope.UNDETERMINED and not self.scope_reason:
            raise ValueError("an undetermined scope must say why it is undetermined")
        if self.scope is not DemandScope.UNDETERMINED and not self.scope_evidence:
            raise ValueError("a determined scope needs at least one evidence span")
        if self.satisfaction is not Satisfaction.NOT_ESTABLISHED:
            if not self.satisfaction_evidence:
                raise ValueError("a satisfaction verdict needs an evidence span")
            if self.satisfaction_source is None:
                raise ValueError(
                    "a satisfaction verdict must say whether it was observed or merely claimed"
                )
        if self.satisfaction is Satisfaction.NOT_ESTABLISHED and not self.satisfaction_reason:
            raise ValueError("a not-established satisfaction must say what is missing")
        return self

    @property
    def established(self) -> bool:
        """True only when both questions are settled by evidence."""
        return (
            self.scope is not DemandScope.UNDETERMINED
            and self.satisfaction is not Satisfaction.NOT_ESTABLISHED
        )

    def as_record(self) -> dict[str, Any]:
        """Project into the canonical record shape, preserving provenance and abstentions."""
        return {
            "kind": "demand",
            "id": self.demand_id,
            "label": self.label,
            "addressee": self.addressee,
            "window": {
                "start": self.window_start.isoformat() if self.window_start else None,
                "end": self.window_end.isoformat() if self.window_end else None,
            },
            "scope": {
                "role": self.scope.value,
                "evidence": [span.model_dump() for span in self.scope_evidence],
                "chain": self.chain.model_dump() if self.chain else None,
                "reason": self.scope_reason,
            },
            "satisfaction": {
                "verdict": self.satisfaction.value,
                "source": self.satisfaction_source.value if self.satisfaction_source else None,
                "evidence": [span.model_dump() for span in self.satisfaction_evidence],
                "reason": self.satisfaction_reason,
            },
            "review_status": self.review_status,
            "notes": self.notes,
        }


# --- Reconciliation with the additive locked DemandClaim (#929, Stage 2) ---------
# The locked Stage 2 model (PR #939) carries demand scope/satisfaction through an
# optional `Candidate.demand_claim`; the canonical projection copies it into
# `analysis.demands[].metadata` under flat keys. This standalone contract speaks its
# own enum names. The crosswalk below is the ONE mapping between the two vocabularies
# so a consumer reading `analysis.demands[].metadata` sees the same shape regardless of
# which contract produced the reading. It is read-only: no attribute is mutated, and
# `as_record()` keeps its existing shape (provisional, not wired).

CROSSWALK_SUPPLIED_KEYS = ("scope", "satisfaction", "satisfaction_source", "in_chain", "addressee")


def demand_assertion_canonical_metadata(assertion: DemandAssertion) -> dict[str, str | bool]:
    """Project a `DemandAssertion` into the canonical demand metadata shape.

    Keys match what `postprocess` writes for a demand whose reading supplied the
    locked `demand_claim` fields: an absent key means "never asked", exactly as in the
    locked path. Abstentions map to the locked vocabulary's explicit values
    (`undetermined` -> `not_decidable`, `not_established` -> `not_recorded`), which are
    verdicts, not omissions.
    """
    scope_map = {
        DemandScope.DEMOCRATIC: "democratic",
        DemandScope.POPULAR: "popular",
        DemandScope.UNDETERMINED: "not_decidable",
    }
    satisfaction_map = {
        Satisfaction.MET: "satisfied",
        Satisfaction.REFUSED: "refused",
        Satisfaction.PARTIAL: "partially_satisfied",
        Satisfaction.PENDING: "pending",
        Satisfaction.NOT_ESTABLISHED: "not_recorded",
    }
    metadata: dict[str, str | bool] = {"scope": scope_map[assertion.scope]}
    metadata["satisfaction"] = satisfaction_map[assertion.satisfaction]
    if assertion.satisfaction_source is not None:
        metadata["satisfaction_source"] = assertion.satisfaction_source.value
    if assertion.scope is DemandScope.POPULAR:
        metadata["in_chain"] = True
    elif assertion.scope is DemandScope.DEMOCRATIC:
        metadata["in_chain"] = False
    if assertion.addressee is not None:
        metadata["addressee"] = assertion.addressee
    return metadata


# --- Membership consistency (#925/#935 checklist: disagreement is insufficient evidence) ----------
# A popular scope is a claim about *membership*: "this demand is linked to those demands". Two records can
# disagree about that. The checklist is explicit that such a disagreement is reported as insufficient
# evidence and is never silently repaired — picking a winner would erase exactly the case a reviewer needs
# to see. These models are read-only: no assertion is mutated, no scope is rewritten, no chain is edited.


class MembershipConflictKind(StrEnum):
    """The three ways two otherwise valid demand records can disagree about membership."""

    SCOPE_CONTRADICTION = "scope_contradiction"  # A says popular-with-B; B says it is isolated
    ASYMMETRIC_LINK = "asymmetric_link"  # A links B, but B does not link A back
    DANGLING_REFERENCE = "dangling_reference"  # a chain names a demand id that is not in the set


class MembershipConflict(BaseModel):
    """One disagreement, with the evidence a reviewer needs and an explicit abstention verdict."""

    kind: MembershipConflictKind
    demand_ids: list[str] = Field(min_length=1)
    reason: str = Field(min_length=1)
    verdict: str = Field(
        default="insufficient_evidence",
        description="always insufficient_evidence — the check never chooses between the records",
    )


class MembershipReport(BaseModel):
    """The whole consistency picture for one set of demand assertions."""

    checked: int = Field(ge=0)
    consistent: bool
    conflicts: list[MembershipConflict] = Field(default_factory=list)

    @property
    def verdict(self) -> str:
        """Consistent, or insufficient evidence — never a repaired scope."""
        return "consistent" if self.consistent else "insufficient_evidence"


def check_membership_consistency(assertions: list[DemandAssertion]) -> MembershipReport:
    """Report disagreements about demand membership; never repair them.

    Three rules, each a failure mode the issue names:

    - **A scope contradiction.** One record claims a popular chain that includes another demand, while that
      other demand asserts it is democratic (isolated). Both cannot be true. Reported, not resolved.
    - **An asymmetric link.** A's chain lists B, but B's chain does not list A. A one-sided link is weaker
      than a stated equivalence, so it is flagged rather than read as a chain.
    - **A dangling reference.** A chain names a demand id that is absent from the set; membership cannot be
      checked against a record that is not there.

    Consistent chains produce no conflicts. Duplicate ids are the caller's error and raise ``ValueError``:
    membership is meaningless when two records share an identity.
    """
    by_id: dict[str, DemandAssertion] = {}
    for assertion in assertions:
        if assertion.demand_id in by_id:
            raise ValueError(f"duplicate demand id in membership check: {assertion.demand_id}")
        by_id[assertion.demand_id] = assertion

    conflicts: list[MembershipConflict] = []

    for assertion in assertions:
        chain = assertion.chain
        if chain is None:
            continue
        for linked_id in chain.linked_demand_ids:
            if linked_id == assertion.demand_id:
                continue  # a self-reference is a malformed chain, handled by ChainEvidence validation
            linked = by_id.get(linked_id)
            if linked is None:
                conflicts.append(
                    MembershipConflict(
                        kind=MembershipConflictKind.DANGLING_REFERENCE,
                        demand_ids=[assertion.demand_id, linked_id],
                        reason=(
                            f"'{assertion.demand_id}' links '{linked_id}', which is not among the checked "
                            "demands; membership cannot be verified against a missing record"
                        ),
                    )
                )
                continue
            if assertion.scope is DemandScope.POPULAR and linked.scope is DemandScope.DEMOCRATIC:
                conflicts.append(
                    MembershipConflict(
                        kind=MembershipConflictKind.SCOPE_CONTRADICTION,
                        demand_ids=[assertion.demand_id, linked_id],
                        reason=(
                            f"'{assertion.demand_id}' claims a popular chain that includes '{linked_id}', "
                            f"but '{linked_id}' asserts it is an isolated democratic demand"
                        ),
                    )
                )
            if assertion.scope is DemandScope.POPULAR:
                linked_chain = linked.chain.linked_demand_ids if linked.chain else []
                if assertion.demand_id not in linked_chain:
                    conflicts.append(
                        MembershipConflict(
                            kind=MembershipConflictKind.ASYMMETRIC_LINK,
                            demand_ids=[assertion.demand_id, linked_id],
                            reason=(
                                f"'{assertion.demand_id}' links '{linked_id}', but '{linked_id}' does not "
                                "link back; a one-sided link is not a stated equivalence"
                            ),
                        )
                    )

    return MembershipReport(
        checked=len(assertions),
        consistent=not conflicts,
        conflicts=conflicts,
    )
