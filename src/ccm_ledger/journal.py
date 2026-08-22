"""Deterministic verification for tenant-scoped append-only audit journals."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from .canonical import require_digest, sha256_digest, stable_identifier
from .models import Guid, NonEmpty, StableId, StrictModel, UTCDateTime, _assert_safe_json


class AuditEventType(str, Enum):
    EVIDENCE_RECORDED = "evidence_recorded"
    REFERENCE_RECORDED = "reference_recorded"
    LIFECYCLE_RECORDED = "lifecycle_recorded"
    INTEGRITY_VERIFIED = "integrity_verified"
    RETENTION_REVIEWED = "retention_reviewed"


class JournalEntry(StrictModel):
    """One sealed entry in a tenant-scoped hash-linked audit journal."""

    schema_version: Literal["ccm.ledger/v1"] = "ccm.ledger/v1"
    entry_id: StableId | None = None
    tenant_id: Guid
    sequence: int = Field(ge=1)
    previous_entry_hash: str | None = None
    event_type: AuditEventType
    actor_class: StableId
    occurred_at: UTCDateTime
    event_payload: dict[str, Any] = Field(json_schema_extra={"additionalProperties": True})
    entry_hash: str | None = None

    @field_validator("previous_entry_hash", "entry_hash")
    @classmethod
    def _validate_hashes(cls, value: str | None) -> str | None:
        return None if value is None else require_digest(value)

    @field_validator("event_payload")
    @classmethod
    def _validate_event_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        _assert_safe_json(value)
        return value

    @model_validator(mode="after")
    def _validate_genesis(self) -> JournalEntry:
        if (self.sequence == 1) != (self.previous_entry_hash is None):
            raise ValueError(
                "first journal entry must have no previous hash; later entries must have one"
            )
        return self

    def hash_projection(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"entry_hash", "entry_id"}, exclude_none=True)

    def seal(self) -> JournalEntry:
        digest = sha256_digest(self.hash_projection())
        identifier = stable_identifier("journal", {"tenant_id": self.tenant_id, "hash": digest})
        return self.model_copy(update={"entry_id": identifier, "entry_hash": digest})

    def verify_integrity(self) -> bool:
        if self.entry_id is None or self.entry_hash is None:
            return False
        digest = sha256_digest(self.hash_projection())
        expected_id = stable_identifier("journal", {"tenant_id": self.tenant_id, "hash": digest})
        return self.entry_hash == digest and self.entry_id == expected_id


class VerificationCode(str, Enum):
    VALID = "valid"
    EMPTY = "empty"
    TENANT_MISMATCH = "tenant_mismatch"
    SEQUENCE_GAP = "sequence_gap"
    PREVIOUS_HASH_MISMATCH = "previous_hash_mismatch"
    ENTRY_HASH_MISMATCH = "entry_hash_mismatch"


class JournalVerification(StrictModel):
    valid: bool
    code: VerificationCode
    checked_entries: int = Field(ge=0)
    head_hash: str | None = None
    detail: NonEmpty


def verify_journal(entries: tuple[JournalEntry, ...]) -> JournalVerification:
    """Verify a fully supplied tenant journal without I/O, mutation, or clock reads."""
    if not entries:
        return JournalVerification(
            valid=True,
            code=VerificationCode.EMPTY,
            checked_entries=0,
            detail="empty journal is structurally valid",
        )
    tenant_id = entries[0].tenant_id
    previous_hash: str | None = None
    for expected_sequence, entry in enumerate(entries, start=1):
        if entry.tenant_id != tenant_id:
            return JournalVerification(
                valid=False,
                code=VerificationCode.TENANT_MISMATCH,
                checked_entries=expected_sequence - 1,
                detail="journal entries must share one tenant",
            )
        if entry.sequence != expected_sequence:
            return JournalVerification(
                valid=False,
                code=VerificationCode.SEQUENCE_GAP,
                checked_entries=expected_sequence - 1,
                detail="journal sequences must start at one and increase by one",
            )
        if entry.previous_entry_hash != previous_hash:
            return JournalVerification(
                valid=False,
                code=VerificationCode.PREVIOUS_HASH_MISMATCH,
                checked_entries=expected_sequence - 1,
                detail="journal previous hash does not match the prior sealed entry",
            )
        if not entry.verify_integrity():
            return JournalVerification(
                valid=False,
                code=VerificationCode.ENTRY_HASH_MISMATCH,
                checked_entries=expected_sequence - 1,
                detail="journal entry hash does not verify",
            )
        previous_hash = entry.entry_hash
    return JournalVerification(
        valid=True,
        code=VerificationCode.VALID,
        checked_entries=len(entries),
        head_hash=previous_hash,
        detail="journal hash chain verifies",
    )
