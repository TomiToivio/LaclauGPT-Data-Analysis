"""The relevance policy: what may pass to Stage 1, what is held, and why.

Three properties are structural, not stylistic:

* **A failure is never an exclusion.** Missing text, an unknown language, an unreachable matcher or an
  ambiguous entity leaves the record *pending* and retryable. Defaulting to "not relevant" would
  shrink the corpus along whatever was flaky that hour.
* **Hold, not reject.** In gating modes an unmatched or uncertain record is held for review, and the
  raw record is retained regardless of the decision.
* **Every decision cites its rules.** ``reason_codes`` and ``matched_rules`` make a decision
  reproducible and re-evaluable when the policy version changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: The six modes proposed in issue #273.
MODES = (
    "enrich_only",
    "topic_only",
    "entity_only",
    "topic_or_entity",
    "topic_and_entity",
    "manual_only",
)

#: Modes in which nothing is ever excluded on relevance alone.
GATING_MODES = MODES

REASON_INSUFFICIENT_TEXT = "insufficient_text"
REASON_LANGUAGE_UNKNOWN = "language_unknown"
REASON_LANGUAGE_NOT_ALLOWED = "language_not_allowed"
REASON_LANGUAGE_BLOCKED = "language_blocked"
REASON_NO_TOPIC_MATCH = "no_topic_match"
REASON_NO_ENTITY_MATCH = "no_entity_match"
REASON_ENTITY_AMBIGUOUS = "entity_ambiguous"
REASON_BELOW_THRESHOLD = "below_threshold"
REASON_MANUAL_APPROVED = "manual_approved"
REASON_MANUAL_REJECTED = "manual_rejected"
REASON_POLICY_ERROR = "policy_error"


@dataclass(frozen=True)
class Decision:
    """What Stage 0 concluded, and the evidence for it."""

    routing: str  # approved | hold | rejected
    mode: str
    policy_version: str
    reason_codes: tuple[str, ...] = ()
    matched_rules: tuple[str, ...] = ()
    language_allowed: bool = True

    @property
    def approved(self) -> bool:
        return self.routing == "approved"


@dataclass(frozen=True)
class PolicyInput:
    """Everything the policy is allowed to consider. No hidden state, no defaults from the store."""

    mode: str = "topic_or_entity"
    policy_version: str = ""
    text_present: bool = True
    language: str = "und"
    language_confidence: float = 0.0
    language_uncertain: bool = False
    language_allow: tuple[str, ...] = ()
    language_block: tuple[str, ...] = ()
    language_threshold: float = 0.5
    allow_unknown_language: bool = True
    topic_matches: tuple[str, ...] = ()
    entity_matches: tuple[str, ...] = ()
    unresolved_entities: tuple[str, ...] = ()
    manual_decision: str = ""  # approved | rejected | ""
    overrides: tuple[str, ...] = field(default=())


def _language_verdict(payload: PolicyInput) -> tuple[bool, tuple[str, ...]]:
    """Language eligibility, independent of topic/entity rules."""
    reasons: list[str] = []
    code = (payload.language or "und").casefold()

    if payload.language_allow and code not in {item.casefold() for item in payload.language_allow}:
        return False, (REASON_LANGUAGE_NOT_ALLOWED,)
    if code in {item.casefold() for item in payload.language_block}:
        return False, (REASON_LANGUAGE_BLOCKED,)
    if code in ("", "und"):
        reasons.append(REASON_LANGUAGE_UNKNOWN)
    if payload.language_uncertain or payload.language_confidence < payload.language_threshold:
        reasons.append(REASON_LANGUAGE_UNKNOWN)
    return True, tuple(reasons)


def decide(payload: PolicyInput) -> Decision:
    """Apply the configured policy to one record's Stage 0 evidence."""
    mode = payload.mode if payload.mode in MODES else "topic_or_entity"

    # A human decision outranks relevance, never access control (enforced elsewhere).
    if payload.manual_decision == "approved":
        return Decision(
            "approved",
            mode,
            payload.policy_version,
            (REASON_MANUAL_APPROVED,),
            tuple(payload.overrides),
        )
    if payload.manual_decision == "rejected":
        return Decision(
            "rejected",
            mode,
            payload.policy_version,
            (REASON_MANUAL_REJECTED,),
            tuple(payload.overrides),
        )

    if not payload.text_present:
        return Decision("hold", mode, payload.policy_version, (REASON_INSUFFICIENT_TEXT,), ())

    allowed, language_reasons = _language_verdict(payload)
    if not allowed:
        return Decision("hold", mode, payload.policy_version, language_reasons, ())

    # An unknown or uncertain language in a project that does not allow one is a hold, even when a
    # topic matched: the match may well have come from text the project cannot read.
    if not payload.allow_unknown_language and language_reasons:
        return Decision("hold", mode, payload.policy_version, language_reasons, ())

    if mode == "manual_only":
        return Decision("hold", mode, payload.policy_version, ("manual_review_required",), ())

    has_topic = bool(payload.topic_matches)
    has_entity = bool(payload.entity_matches)
    reasons = list(language_reasons)
    matched = tuple([*payload.topic_matches, *payload.entity_matches])

    if mode == "enrich_only":
        # Shadow mode: record the evidence, forward everything, hold nothing on relevance.
        return Decision("approved", mode, payload.policy_version, tuple(reasons), matched)

    if mode == "topic_only" and not has_topic:
        reasons.append(REASON_NO_TOPIC_MATCH)
        return Decision("hold", mode, payload.policy_version, tuple(reasons), matched)
    if mode == "entity_only" and not has_entity:
        reasons.append(REASON_NO_ENTITY_MATCH)
        return Decision("hold", mode, payload.policy_version, tuple(reasons), matched)
    if mode == "topic_or_entity" and not (has_topic or has_entity):
        reasons.extend([REASON_NO_TOPIC_MATCH, REASON_NO_ENTITY_MATCH])
        return Decision("hold", mode, payload.policy_version, tuple(reasons), matched)
    if mode == "topic_and_entity" and not (has_topic and has_entity):
        reasons.append(REASON_NO_TOPIC_MATCH if not has_topic else REASON_NO_ENTITY_MATCH)
        return Decision("hold", mode, payload.policy_version, tuple(reasons), matched)

    # An unresolved entity alongside a matching topic is a candidate, not a settled match.
    if payload.unresolved_entities and not has_entity:
        reasons.append(REASON_ENTITY_AMBIGUOUS)

    return Decision("approved", mode, payload.policy_version, tuple(reasons), matched)
