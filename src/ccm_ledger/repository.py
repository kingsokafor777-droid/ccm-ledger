"""PostgreSQL-compatible append operations expressed as parameterized repository commands."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .journal import JournalEntry
from .models import EvidenceObject, EvidenceReference, LifecycleEvent


class Cursor(Protocol):
    def fetchone(self) -> Any: ...


class LedgerConnection(Protocol):
    def execute(self, query: str, params: Sequence[Any] | None = None) -> Cursor: ...


@dataclass(frozen=True)
class Command:
    sql: str
    params: tuple[Any, ...]


def _json(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def insert_evidence(evidence: EvidenceObject) -> Command:
    if (
        not evidence.verify_integrity()
        or evidence.evidence_id is None
        or evidence.content_hash is None
    ):
        raise ValueError("evidence must be sealed and integrity-valid before persistence")
    return Command(
        sql=(
            "INSERT INTO ccm_ledger.evidence_object (evidence_id, tenant_id, kind, subject_type, "
            "subject_id, observed_at, retention_until, expires_at, source_system, source_locator, "
            "payload, content_hash) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s) "
            "ON CONFLICT (tenant_id, content_hash) DO NOTHING"
        ),
        params=(
            evidence.evidence_id,
            evidence.tenant_id,
            evidence.kind.value,
            evidence.subject_type,
            evidence.subject_id,
            evidence.observed_at,
            evidence.retention_until,
            evidence.expires_at,
            evidence.source_system,
            evidence.source_locator,
            _json(evidence.payload),
            evidence.content_hash,
        ),
    )


def insert_reference(reference: EvidenceReference) -> Command:
    if (
        not reference.verify_integrity()
        or reference.reference_id is None
        or reference.content_hash is None
    ):
        raise ValueError("evidence reference must be sealed and integrity-valid before persistence")
    return Command(
        sql=(
            "INSERT INTO ccm_ledger.evidence_reference "
            "(reference_id, tenant_id, evidence_hash, relation, "
            "target_type, target_id, recorded_at, metadata, content_hash) VALUES "
            "(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)"
        ),
        params=(
            reference.reference_id,
            reference.tenant_id,
            reference.evidence_hash,
            reference.relation.value,
            reference.target_type,
            reference.target_id,
            reference.recorded_at,
            _json(reference.metadata),
            reference.content_hash,
        ),
    )


def insert_lifecycle_event(event: LifecycleEvent) -> Command:
    if not event.verify_integrity() or event.event_id is None or event.event_hash is None:
        raise ValueError("lifecycle event must be sealed and integrity-valid before persistence")
    return Command(
        sql=(
            "INSERT INTO ccm_ledger.evidence_lifecycle_event "
            "(event_id, tenant_id, evidence_hash, sequence, "
            "previous_event_hash, action, occurred_at, actor_class, reason, event_hash) VALUES "
            "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        ),
        params=(
            event.event_id,
            event.tenant_id,
            event.evidence_hash,
            event.sequence,
            event.previous_event_hash,
            event.action.value,
            event.occurred_at,
            event.actor_class,
            event.reason,
            event.event_hash,
        ),
    )


def insert_journal_entry(entry: JournalEntry) -> Command:
    if not entry.verify_integrity() or entry.entry_id is None or entry.entry_hash is None:
        raise ValueError("journal entry must be sealed and integrity-valid before persistence")
    return Command(
        sql=(
            "INSERT INTO ccm_ledger.audit_journal_entry "
            "(entry_id, tenant_id, sequence, previous_entry_hash, "
            "event_type, actor_class, occurred_at, event_payload, entry_hash) VALUES "
            "(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)"
        ),
        params=(
            entry.entry_id,
            entry.tenant_id,
            entry.sequence,
            entry.previous_entry_hash,
            entry.event_type.value,
            entry.actor_class,
            entry.occurred_at,
            _json(entry.event_payload),
            entry.entry_hash,
        ),
    )


def append(connection: LedgerConnection, command: Command) -> None:
    """Execute one prevalidated parameterized append command with a DB-API-compatible connection."""
    connection.execute(command.sql, command.params)
