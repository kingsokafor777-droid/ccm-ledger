from __future__ import annotations

from ccm_ledger import EvidenceKind, EvidenceObject

TENANT_ID = "11111111-1111-4111-8111-111111111111"
OBSERVED_AT = "2026-08-21T17:42:00Z"


def evidence(**updates: object) -> EvidenceObject:
    values: dict[str, object] = {
        "tenant_id": TENANT_ID,
        "kind": EvidenceKind.COLLECTION_SNAPSHOT,
        "subject_type": "azure_subscription",
        "subject_id": "22222222-2222-4222-8222-222222222222",
        "observed_at": OBSERVED_AT,
        "retention_until": "2026-12-31T00:00:00Z",
        "expires_at": "2026-09-21T00:00:00Z",
        "source_system": "ccm_azure",
        "source_locator": "fixtures/subscription-snapshot.bundle.json",
        "payload": {"coverage": "complete", "source_hash": "sha256:" + ("a" * 64)},
    }
    values.update(updates)
    return EvidenceObject(**values)
