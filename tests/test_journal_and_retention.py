from __future__ import annotations

import pytest

from ccm_ledger import (
    AuditEventType,
    JournalEntry,
    LifecycleAction,
    LifecycleEvent,
    LifecycleState,
    VerificationCode,
    retention_candidates,
    verify_journal,
)
from ccm_ledger.retention import lifecycle_state

from .helpers import TENANT_ID, evidence


def _journal() -> tuple[JournalEntry, JournalEntry]:
    first = JournalEntry(
        tenant_id=TENANT_ID,
        sequence=1,
        event_type=AuditEventType.EVIDENCE_RECORDED,
        actor_class="collector",
        occurred_at="2026-08-21T17:42:00Z",
        event_payload={"evidence_hash": "sha256:" + ("a" * 64)},
    ).seal()
    assert first.entry_hash is not None
    second = JournalEntry(
        tenant_id=TENANT_ID,
        sequence=2,
        previous_entry_hash=first.entry_hash,
        event_type=AuditEventType.INTEGRITY_VERIFIED,
        actor_class="verifier",
        occurred_at="2026-08-22T17:42:00Z",
        event_payload={"result": "valid"},
    ).seal()
    return first, second


def test_journal_verification_handles_valid_empty_and_integrity_failures() -> None:
    first, second = _journal()
    result = verify_journal((first, second))
    assert result.valid and result.code == VerificationCode.VALID
    assert verify_journal(()).code == VerificationCode.EMPTY
    assert (
        verify_journal((first.model_copy(update={"sequence": 2}),)).code
        == VerificationCode.SEQUENCE_GAP
    )
    assert verify_journal(
        (first, second.model_copy(update={"previous_entry_hash": None}))
    ).code == (VerificationCode.PREVIOUS_HASH_MISMATCH)
    assert verify_journal((first.model_copy(update={"event_payload": {"bad": True}}),)).code == (
        VerificationCode.ENTRY_HASH_MISMATCH
    )
    assert verify_journal(
        (first, second.model_copy(update={"tenant_id": "22222222-2222-4222-8222-222222222222"}))
    ).code == (VerificationCode.TENANT_MISMATCH)


def test_retention_candidates_respect_hold_expiry_and_caller_time() -> None:
    stored = evidence().seal()
    assert stored.content_hash is not None
    hold = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        sequence=1,
        action=LifecycleAction.HOLD_PLACED,
        occurred_at="2026-10-01T00:00:00Z",
        actor_class="records_officer",
        reason="investigation hold",
    ).seal()
    held = retention_candidates((stored,), (hold,), as_of="2027-01-01T00:00:00Z")[0]
    assert held.state == LifecycleState.ON_HOLD and not held.eligible_for_review
    assert hold.event_hash is not None
    released = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        sequence=2,
        previous_event_hash=hold.event_hash,
        action=LifecycleAction.HOLD_RELEASED,
        occurred_at="2026-10-02T00:00:00Z",
        actor_class="records_officer",
        reason="hold released",
    ).seal()
    candidate = retention_candidates((stored,), (hold, released), as_of="2027-01-01T00:00:00Z")[0]
    assert candidate.state == LifecycleState.ACTIVE and candidate.eligible_for_review
    expired = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        sequence=3,
        previous_event_hash=released.event_hash,
        action=LifecycleAction.EXPIRED,
        occurred_at="2027-01-02T00:00:00Z",
        actor_class="records_officer",
        reason="expiry recorded",
    ).seal()
    post_expiry = retention_candidates(
        (stored,), (hold, released, expired), as_of="2027-02-01T00:00:00Z"
    )[0]
    assert post_expiry.state == LifecycleState.EXPIRED and not post_expiry.eligible_for_review
    with pytest.raises(ValueError):
        retention_candidates((stored,), (), as_of="not-a-time")


def test_retention_handles_not_due_purge_and_malformed_lifecycle_boundaries() -> None:
    stored = evidence().seal()
    assert stored.content_hash is not None
    not_due = retention_candidates((stored,), (), as_of="2026-08-22T00:00:00Z")[0]
    assert not_due.reason == "retention horizon not reached" and not not_due.eligible_for_review
    purge = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        sequence=1,
        action=LifecycleAction.PURGE_REQUESTED,
        occurred_at="2027-01-01T00:00:00Z",
        actor_class="records_officer",
        reason="authorized review requested",
    ).seal()
    purged = retention_candidates((stored,), (purge,), as_of="2027-01-02T00:00:00Z")[0]
    assert purged.state == LifecycleState.PURGE_REQUESTED and not purged.eligible_for_review
    assert lifecycle_state((purge,)) == LifecycleState.PURGE_REQUESTED
    with pytest.raises(ValueError):
        retention_candidates(
            (stored,),
            (purge.model_copy(update={"event_hash": "sha256:" + ("0" * 64)}),),
            as_of="2027-01-02T00:00:00Z",
        )
    wrong_tenant = purge.model_copy(update={"tenant_id": "22222222-2222-4222-8222-222222222222"})
    with pytest.raises(ValueError):
        retention_candidates((stored,), (wrong_tenant,), as_of="2027-01-02T00:00:00Z")
    with pytest.raises(ValueError):
        retention_candidates(
            (stored,),
            (purge.model_copy(update={"sequence": 2, "previous_event_hash": None}),),
            as_of="2027-01-02T00:00:00Z",
        )
    with pytest.raises(ValueError):
        retention_candidates((evidence(),), (), as_of="2027-01-02T00:00:00Z")
