"""Pre-dispatch checks: freshness, approval, relevance and security (#841).

Stage 0 decides *relevance*. It does not decide whether a record may be started right now: that
needs the record's publication time, its approval state and its security status, evaluated at the
moment of dispatch and again at worker start. Keeping those checks here — separate from the policy
decision — is what stops a manual approval from becoming a way around the age cutoff.

Rules, straight from the parent specification:

* newest-first is a *selection* rule; this module only answers "may this record start?".
* a live record older than the window (168 h by default, boundary inclusive) may not start.
* an unknown, invalid or implausibly future publication time is a metadata problem, not freshness:
  it goes to review rather than being treated as new.
* a human approval overrides a relevance hold, never security, and never the age cutoff.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

DEFAULT_MAX_AGE_HOURS = 168

REASON_STALE = "stale_beyond_window"
REASON_FUTURE = "published_in_future"
REASON_UNKNOWN_DATE = "publication_time_unknown"
REASON_NOT_APPROVED = "not_approved_for_processing"
REASON_RELEVANCE_HOLD = "stage0_hold"
REASON_REJECTED = "stage0_rejected"
REASON_SECURITY = "security_block"
REASON_ALREADY_PROCESSED = "already_processed"


@dataclass(frozen=True)
class DispatchVerdict:
    allowed: bool
    reason_codes: tuple[str, ...] = ()

    def __bool__(self) -> bool:  # so `if verdict:` reads as "may start"
        return self.allowed


def _parse_utc(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def check_dispatch(
    record: Mapping[str, Any],
    *,
    now: datetime | None = None,
    max_age_hours: int = DEFAULT_MAX_AGE_HOURS,
    require_approval: bool = True,
) -> DispatchVerdict:
    """May this record start Stage 1? Every check is explicit; nothing defaults to yes."""
    moment = now or datetime.now(timezone.utc)
    reasons: list[str] = []

    security = record.get("security") or {}
    if isinstance(security, Mapping) and (security.get("blocked") or security.get("restricted")):
        reasons.append(REASON_SECURITY)

    routing = str(record.get("routing") or record.get("stage_0_routing") or "").casefold()
    if routing == "rejected":
        reasons.append(REASON_REJECTED)
    elif require_approval:
        approved = (
            record.get("approved") is True
            or str(record.get("approval_state") or "").casefold() == "approved"
        )
        manual = str(record.get("manual_decision") or "").casefold() == "approved"
        if not (approved or manual):
            reasons.append(REASON_NOT_APPROVED if routing != "hold" else REASON_RELEVANCE_HOLD)

    if record.get("processed_at") or record.get("stage1_started_at"):
        reasons.append(REASON_ALREADY_PROCESSED)

    published = _parse_utc(record.get("published_at"))
    if published is None:
        reasons.append(REASON_UNKNOWN_DATE)
    else:
        if published > moment + timedelta(
            minutes=5
        ):  # tolerance for clock skew, not for fabrication
            reasons.append(REASON_FUTURE)
        elif moment - published > timedelta(hours=max_age_hours):
            reasons.append(REASON_STALE)

    # Ordered, de-duplicated: the first reason is the one a reviewer sees.
    seen: list[str] = []
    for reason in reasons:
        if reason not in seen:
            seen.append(reason)
    return DispatchVerdict(not seen, tuple(seen))
