from __future__ import annotations

import pytest
from pydantic import ValidationError

from ccm_ledger import (
    EvidenceReference,
    LifecycleAction,
    LifecycleEvent,
    ReferenceRelation,
)

from .helpers import OBSERVED_AT, TENANT_ID, evidence


def test_evidence_seals_content_and_rejects_unsafe_or_invalid_windows() -> None:
    sealed = evidence().seal()
    assert sealed.verify_integrity()
    assert sealed.evidence_id is not None
    assert not sealed.model_copy(update={"subject_id": "changed"}).verify_integrity()
    assert not evidence().verify_integrity()
    with pytest.raises(ValidationError):
        evidence(retention_until="2026-01-01T00:00:00Z")
    with pytest.raises(ValidationError):
        evidence(payload={"ClientSecret": "forbidden"})
    with pytest.raises(ValidationError):
        evidence(payload={"value": 1.5})
    with pytest.raises(ValidationError):
        evidence(payload={"nested": [{"access_token": "forbidden"}]})


def test_reference_and_lifecycle_event_are_content_addressed_and_append_only() -> None:
    stored = evidence().seal()
    assert stored.content_hash is not None
    reference = EvidenceReference(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        relation=ReferenceRelation.SUPPORTS,
        target_type="technical_control",
        target_id="identity_mfa_coverage",
        recorded_at=OBSERVED_AT,
        metadata={"mapping_version": "1.0.0"},
    ).seal()
    assert reference.verify_integrity()
    with pytest.raises(ValidationError):
        EvidenceReference(
            tenant_id=TENANT_ID,
            evidence_hash=stored.content_hash,
            relation=ReferenceRelation.SUPPORTS,
            target_type="technical_control",
            target_id="identity_mfa_coverage",
            recorded_at=OBSERVED_AT,
            metadata={"private_key": "forbidden"},
        )
    first = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        sequence=1,
        action=LifecycleAction.HOLD_PLACED,
        occurred_at="2026-10-01T00:00:00Z",
        actor_class="records_officer",
        reason="investigation hold",
    ).seal()
    assert first.verify_integrity()
    assert first.event_hash is not None
    second = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        sequence=2,
        previous_event_hash=first.event_hash,
        action=LifecycleAction.HOLD_RELEASED,
        occurred_at="2026-10-02T00:00:00Z",
        actor_class="records_officer",
        reason="hold released",
    ).seal()
    assert second.verify_integrity()
    with pytest.raises(ValidationError):
        LifecycleEvent(
            tenant_id=TENANT_ID,
            evidence_hash=stored.content_hash,
            sequence=2,
            action=LifecycleAction.EXPIRED,
            occurred_at="2026-10-03T00:00:00Z",
            actor_class="records_officer",
            reason="missing previous event hash",
        )
