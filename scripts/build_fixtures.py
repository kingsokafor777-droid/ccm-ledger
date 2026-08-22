"""Build sealed synthetic ledger fixtures without database or network access."""

from __future__ import annotations

import json
from pathlib import Path

from ccm_ledger.journal import AuditEventType, JournalEntry
from ccm_ledger.models import (
    EvidenceKind,
    EvidenceObject,
    EvidenceReference,
    LifecycleAction,
    LifecycleEvent,
    ReferenceRelation,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
TENANT_ID = "11111111-1111-4111-8111-111111111111"
OBSERVED_AT = "2026-08-21T17:42:00Z"


def dump(name: str, payload: object) -> None:
    (FIXTURES / name).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    FIXTURES.mkdir(exist_ok=True)
    evidence = EvidenceObject(
        tenant_id=TENANT_ID,
        kind=EvidenceKind.COLLECTION_SNAPSHOT,
        subject_type="azure_subscription",
        subject_id="22222222-2222-4222-8222-222222222222",
        observed_at=OBSERVED_AT,
        retention_until="2026-12-31T00:00:00Z",
        expires_at="2026-09-21T00:00:00Z",
        source_system="ccm_azure",
        source_locator="fixtures/subscription-snapshot.bundle.json",
        payload={"coverage": "complete", "source_hash": "sha256:" + ("a" * 64)},
    ).seal()
    assert evidence.evidence_id is not None
    assert evidence.content_hash is not None
    reference = EvidenceReference(
        tenant_id=TENANT_ID,
        evidence_hash=evidence.content_hash,
        relation=ReferenceRelation.SUPPORTS,
        target_type="technical_control",
        target_id="identity_mfa_coverage",
        recorded_at=OBSERVED_AT,
        metadata={"mapping_version": "1.0.0"},
    ).seal()
    first_lifecycle = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=evidence.content_hash,
        sequence=1,
        action=LifecycleAction.HOLD_PLACED,
        occurred_at="2026-10-01T00:00:00Z",
        actor_class="records_officer",
        reason="investigation hold",
    ).seal()
    first_journal = JournalEntry(
        tenant_id=TENANT_ID,
        sequence=1,
        event_type=AuditEventType.EVIDENCE_RECORDED,
        actor_class="collector",
        occurred_at=OBSERVED_AT,
        event_payload={"evidence_hash": evidence.content_hash},
    ).seal()
    assert first_journal.entry_hash is not None
    second_journal = JournalEntry(
        tenant_id=TENANT_ID,
        sequence=2,
        previous_entry_hash=first_journal.entry_hash,
        event_type=AuditEventType.LIFECYCLE_RECORDED,
        actor_class="records_officer",
        occurred_at="2026-10-01T00:00:00Z",
        event_payload={"event_hash": first_lifecycle.event_hash},
    ).seal()
    dump("evidence.json", [evidence.model_dump(mode="json")])
    dump("evidence-reference.json", reference.model_dump(mode="json"))
    dump("lifecycle-events.json", [first_lifecycle.model_dump(mode="json")])
    dump(
        "audit-journal.json",
        [first_journal.model_dump(mode="json"), second_journal.model_dump(mode="json")],
    )


if __name__ == "__main__":
    main()
