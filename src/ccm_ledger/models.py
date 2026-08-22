"""Strict versioned contracts for content-addressed evidence and retention lifecycle events."""

from __future__ import annotations

import re
from collections.abc import Mapping
from enum import Enum
from typing import Annotated, Any, Final, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .canonical import (
    CanonicalizationError,
    canonical_json,
    require_digest,
    sha256_digest,
    stable_identifier,
)

LEDGER_SCHEMA_VERSION: Final = "ccm.ledger/v1"
GUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
UTC_TIMESTAMP_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$")
SENSITIVE_KEYS = frozenset(
    {
        "accesskey",
        "accesskeyid",
        "accesstoken",
        "bearertoken",
        "clientsecret",
        "connectionstring",
        "privatekey",
        "secret",
        "secretvalue",
        "storageaccountkey",
    }
)

StableId = Annotated[str, StringConstraints(pattern=ID_PATTERN.pattern)]
Guid = Annotated[str, StringConstraints(pattern=GUID_PATTERN.pattern)]
UTCDateTime = Annotated[str, StringConstraints(pattern=UTC_TIMESTAMP_PATTERN.pattern)]
NonEmpty = Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class StrictModel(BaseModel):
    """Shared fail-closed configuration for all public ledger contracts."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class EvidenceKind(str, Enum):
    COLLECTION_SNAPSHOT = "collection_snapshot"
    NORMALIZED_FACTS = "normalized_facts"
    ASSESSMENT_INPUT = "assessment_input"
    AUDIT_EXPORT = "audit_export"
    SUPPORTING_DOCUMENT = "supporting_document"


class ReferenceRelation(str, Enum):
    COLLECTED_FROM = "collected_from"
    SUPPORTS = "supports"
    DERIVED_FROM = "derived_from"
    ATTACHED_TO = "attached_to"


class LifecycleAction(str, Enum):
    RETENTION_REVIEWED = "retention_reviewed"
    HOLD_PLACED = "hold_placed"
    HOLD_RELEASED = "hold_released"
    EXPIRED = "expired"
    PURGE_REQUESTED = "purge_requested"


def _assert_safe_json(value: Any) -> None:
    try:
        canonical_json(value)
    except CanonicalizationError as exc:
        raise ValueError(str(exc)) from exc
    if isinstance(value, Mapping):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", key.lower()) if isinstance(key, str) else ""
            if normalized in SENSITIVE_KEYS:
                raise ValueError(f"sensitive key '{key}' is forbidden in public ledger payloads")
            _assert_safe_json(child)
    elif isinstance(value, list):
        for child in value:
            _assert_safe_json(child)


class EvidenceObject(StrictModel):
    """Immutable, content-addressed evidence metadata and safe canonical payload."""

    schema_version: Literal["ccm.ledger/v1"] = LEDGER_SCHEMA_VERSION
    evidence_id: StableId | None = None
    tenant_id: Guid
    kind: EvidenceKind
    subject_type: StableId
    subject_id: NonEmpty
    observed_at: UTCDateTime
    retention_until: UTCDateTime
    expires_at: UTCDateTime | None = None
    source_system: StableId
    source_locator: NonEmpty
    payload: dict[str, Any] = Field(json_schema_extra={"additionalProperties": True})
    content_hash: str | None = None

    @field_validator("payload")
    @classmethod
    def _validate_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        _assert_safe_json(value)
        return value

    @field_validator("content_hash")
    @classmethod
    def _validate_hash(cls, value: str | None) -> str | None:
        return None if value is None else require_digest(value)

    @model_validator(mode="after")
    def _validate_retention_window(self) -> EvidenceObject:
        if self.retention_until < self.observed_at:
            raise ValueError("retention_until must not precede observed_at")
        if self.expires_at is not None and self.expires_at < self.observed_at:
            raise ValueError("expires_at must not precede observed_at")
        return self

    def hash_projection(self) -> dict[str, Any]:
        return self.model_dump(
            mode="json", exclude={"content_hash", "evidence_id"}, exclude_none=True
        )

    def seal(self) -> EvidenceObject:
        projection = self.hash_projection()
        digest = sha256_digest(projection)
        identifier = stable_identifier("evidence", {"tenant_id": self.tenant_id, "hash": digest})
        return self.model_copy(update={"evidence_id": identifier, "content_hash": digest})

    def verify_integrity(self) -> bool:
        if self.evidence_id is None or self.content_hash is None:
            return False
        digest = sha256_digest(self.hash_projection())
        expected_id = stable_identifier("evidence", {"tenant_id": self.tenant_id, "hash": digest})
        return self.content_hash == digest and self.evidence_id == expected_id


class EvidenceReference(StrictModel):
    """Immutable association from a sealed evidence object to another CCM subject."""

    schema_version: Literal["ccm.ledger/v1"] = LEDGER_SCHEMA_VERSION
    reference_id: StableId | None = None
    tenant_id: Guid
    evidence_hash: str
    relation: ReferenceRelation
    target_type: StableId
    target_id: NonEmpty
    recorded_at: UTCDateTime
    metadata: dict[str, Any] = Field(
        default_factory=dict, json_schema_extra={"additionalProperties": True}
    )
    content_hash: str | None = None

    @field_validator("evidence_hash", "content_hash")
    @classmethod
    def _validate_hash(cls, value: str | None) -> str | None:
        return None if value is None else require_digest(value)

    @field_validator("metadata")
    @classmethod
    def _validate_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        _assert_safe_json(value)
        return value

    def hash_projection(self) -> dict[str, Any]:
        return self.model_dump(
            mode="json", exclude={"content_hash", "reference_id"}, exclude_none=True
        )

    def seal(self) -> EvidenceReference:
        digest = sha256_digest(self.hash_projection())
        identifier = stable_identifier("evidenceref", {"tenant_id": self.tenant_id, "hash": digest})
        return self.model_copy(update={"reference_id": identifier, "content_hash": digest})

    def verify_integrity(self) -> bool:
        if self.reference_id is None or self.content_hash is None:
            return False
        digest = sha256_digest(self.hash_projection())
        expected_id = stable_identifier(
            "evidenceref", {"tenant_id": self.tenant_id, "hash": digest}
        )
        return self.content_hash == digest and self.reference_id == expected_id


class LifecycleEvent(StrictModel):
    """Append-only evidence retention, hold, expiry, or purge-request event."""

    schema_version: Literal["ccm.ledger/v1"] = LEDGER_SCHEMA_VERSION
    event_id: StableId | None = None
    tenant_id: Guid
    evidence_hash: str
    sequence: int = Field(ge=1)
    previous_event_hash: str | None = None
    action: LifecycleAction
    occurred_at: UTCDateTime
    actor_class: StableId
    reason: NonEmpty
    event_hash: str | None = None

    @field_validator("evidence_hash", "previous_event_hash", "event_hash")
    @classmethod
    def _validate_hashes(cls, value: str | None) -> str | None:
        return None if value is None else require_digest(value)

    @model_validator(mode="after")
    def _validate_genesis(self) -> LifecycleEvent:
        if (self.sequence == 1) != (self.previous_event_hash is None):
            raise ValueError(
                "first lifecycle event must have no previous hash; later events must have one"
            )
        return self

    def hash_projection(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"event_hash", "event_id"}, exclude_none=True)

    def seal(self) -> LifecycleEvent:
        digest = sha256_digest(self.hash_projection())
        identifier = stable_identifier("lifecycle", {"tenant_id": self.tenant_id, "hash": digest})
        return self.model_copy(update={"event_id": identifier, "event_hash": digest})

    def verify_integrity(self) -> bool:
        if self.event_id is None or self.event_hash is None:
            return False
        digest = sha256_digest(self.hash_projection())
        expected_id = stable_identifier("lifecycle", {"tenant_id": self.tenant_id, "hash": digest})
        return self.event_hash == digest and self.event_id == expected_id
