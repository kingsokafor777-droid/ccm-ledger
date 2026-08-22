from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from ccm_ledger import (
    AuditEventType,
    EvidenceReference,
    JournalEntry,
    LifecycleAction,
    LifecycleEvent,
    ReferenceRelation,
    append,
    insert_evidence,
    insert_journal_entry,
    insert_lifecycle_event,
    insert_reference,
)

from .helpers import OBSERVED_AT, TENANT_ID, evidence


class FakeConnection:
    def __init__(self) -> None:
        self.commands: list[tuple[str, Sequence[Any] | None]] = []

    def execute(self, query: str, params: Sequence[Any] | None = None) -> None:
        self.commands.append((query, params))


def test_repository_builds_parameterized_append_only_commands() -> None:
    stored = evidence().seal()
    evidence_command = insert_evidence(stored)
    assert "%s::jsonb" in evidence_command.sql
    assert "ON CONFLICT (tenant_id, content_hash) DO NOTHING" in evidence_command.sql
    assert "fixtures" in str(evidence_command.params)
    assert stored.content_hash is not None
    reference = EvidenceReference(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        relation=ReferenceRelation.SUPPORTS,
        target_type="technical_control",
        target_id="identity_mfa_coverage",
        recorded_at=OBSERVED_AT,
    ).seal()
    assert "evidence_reference" in insert_reference(reference).sql
    entry = JournalEntry(
        tenant_id=TENANT_ID,
        sequence=1,
        event_type=AuditEventType.EVIDENCE_RECORDED,
        actor_class="collector",
        occurred_at=OBSERVED_AT,
        event_payload={"evidence_hash": stored.content_hash},
    ).seal()
    connection = FakeConnection()
    append(connection, evidence_command)
    append(connection, insert_journal_entry(entry))
    lifecycle = LifecycleEvent(
        tenant_id=TENANT_ID,
        evidence_hash=stored.content_hash,
        sequence=1,
        action=LifecycleAction.RETENTION_REVIEWED,
        occurred_at="2026-12-31T00:00:00Z",
        actor_class="records_officer",
        reason="review completed",
    ).seal()
    assert "evidence_lifecycle_event" in insert_lifecycle_event(lifecycle).sql
    append(connection, insert_lifecycle_event(lifecycle))
    assert len(connection.commands) == 3
    with pytest.raises(ValueError):
        insert_evidence(evidence())
    with pytest.raises(ValueError):
        insert_reference(
            EvidenceReference(
                tenant_id=TENANT_ID,
                evidence_hash=stored.content_hash,
                relation=ReferenceRelation.SUPPORTS,
                target_type="technical_control",
                target_id="identity_mfa_coverage",
                recorded_at=OBSERVED_AT,
            )
        )
