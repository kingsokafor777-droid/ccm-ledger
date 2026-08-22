"""Pure lifecycle and retention-candidate derivation for sealed evidence metadata."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from .models import EvidenceObject, LifecycleAction, LifecycleEvent, NonEmpty, StrictModel


class LifecycleState(str, Enum):
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    EXPIRED = "expired"
    PURGE_REQUESTED = "purge_requested"


class RetentionCandidate(StrictModel):
    evidence_id: NonEmpty
    evidence_hash: str
    state: LifecycleState
    eligible_for_review: bool
    reason: NonEmpty


def _parse_utc(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("as_of must be a valid UTC ISO-8601 timestamp") from exc


def _verify_lifecycle_chain(
    evidence: EvidenceObject,
    events: tuple[LifecycleEvent, ...],
) -> None:
    previous_hash: str | None = None
    for sequence, event in enumerate(events, start=1):
        if not event.verify_integrity():
            raise ValueError("all lifecycle events must be sealed and integrity-valid")
        if event.tenant_id != evidence.tenant_id:
            raise ValueError("lifecycle events must belong to the evidence tenant")
        if event.sequence != sequence or event.previous_event_hash != previous_hash:
            raise ValueError("lifecycle event sequence or previous hash does not verify")
        previous_hash = event.event_hash


def lifecycle_state(events: tuple[LifecycleEvent, ...]) -> LifecycleState:
    """Derive lifecycle state from a verified ordered evidence-event stream."""
    state = LifecycleState.ACTIVE
    for event in events:
        if event.action == LifecycleAction.HOLD_PLACED:
            state = LifecycleState.ON_HOLD
        elif event.action == LifecycleAction.HOLD_RELEASED:
            state = LifecycleState.ACTIVE
        elif event.action == LifecycleAction.EXPIRED:
            state = LifecycleState.EXPIRED
        elif event.action == LifecycleAction.PURGE_REQUESTED:
            state = LifecycleState.PURGE_REQUESTED
    return state


def retention_candidates(
    evidence: tuple[EvidenceObject, ...],
    lifecycle_events: tuple[LifecycleEvent, ...],
    *,
    as_of: str,
) -> tuple[RetentionCandidate, ...]:
    """List evidence due for review at a caller-supplied UTC time without deleting data."""
    as_of_time = _parse_utc(as_of)
    candidates: list[RetentionCandidate] = []
    for item in evidence:
        if not item.verify_integrity() or item.evidence_id is None or item.content_hash is None:
            raise ValueError("all evidence must be sealed and integrity-valid")
        related = tuple(
            event for event in lifecycle_events if event.evidence_hash == item.content_hash
        )
        _verify_lifecycle_chain(item, related)
        state = lifecycle_state(related)
        due = _parse_utc(item.retention_until) <= as_of_time
        eligible = due and state not in {
            LifecycleState.EXPIRED,
            LifecycleState.ON_HOLD,
            LifecycleState.PURGE_REQUESTED,
        }
        if state == LifecycleState.ON_HOLD:
            reason = "retention review deferred by active hold"
        elif state == LifecycleState.PURGE_REQUESTED:
            reason = "purge requested; requires authorized operational workflow"
        elif due:
            reason = "retention horizon reached"
        else:
            reason = "retention horizon not reached"
        candidates.append(
            RetentionCandidate(
                evidence_id=item.evidence_id,
                evidence_hash=item.content_hash,
                state=state,
                eligible_for_review=eligible,
                reason=reason,
            )
        )
    return tuple(candidates)
