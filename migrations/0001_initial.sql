BEGIN;

CREATE SCHEMA IF NOT EXISTS ccm_ledger;

CREATE TABLE ccm_ledger.schema_migration (
    version integer PRIMARY KEY,
    applied_by text NOT NULL,
    applied_at timestamptz NOT NULL,
    migration_hash text NOT NULL CHECK (migration_hash ~ '^sha256:[0-9a-f]{64}$')
);

CREATE TABLE ccm_ledger.evidence_object (
    evidence_id text PRIMARY KEY CHECK (evidence_id ~ '^[a-z][a-z0-9_]{1,63}$'),
    tenant_id uuid NOT NULL,
    kind text NOT NULL CHECK (
        kind IN (
            'collection_snapshot',
            'normalized_facts',
            'assessment_input',
            'audit_export',
            'supporting_document'
        )
    ),
    subject_type text NOT NULL CHECK (subject_type ~ '^[a-z][a-z0-9_]{1,63}$'),
    subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 4096),
    observed_at timestamptz NOT NULL,
    retention_until timestamptz NOT NULL,
    expires_at timestamptz,
    source_system text NOT NULL CHECK (source_system ~ '^[a-z][a-z0-9_]{1,63}$'),
    source_locator text NOT NULL CHECK (length(source_locator) BETWEEN 1 AND 4096),
    payload jsonb NOT NULL,
    content_hash text NOT NULL CHECK (content_hash ~ '^sha256:[0-9a-f]{64}$'),
    CONSTRAINT evidence_object_retention_window CHECK (retention_until >= observed_at),
    CONSTRAINT evidence_object_expiry_window CHECK (expires_at IS NULL OR expires_at >= observed_at),
    CONSTRAINT evidence_object_tenant_content_unique UNIQUE (tenant_id, content_hash)
);

CREATE INDEX evidence_object_tenant_subject_idx
    ON ccm_ledger.evidence_object (tenant_id, subject_type, subject_id, observed_at);
CREATE INDEX evidence_object_retention_idx
    ON ccm_ledger.evidence_object (tenant_id, retention_until);
CREATE INDEX evidence_object_payload_gin_idx
    ON ccm_ledger.evidence_object USING gin (payload jsonb_path_ops);

CREATE TABLE ccm_ledger.evidence_reference (
    reference_id text PRIMARY KEY CHECK (reference_id ~ '^[a-z][a-z0-9_]{1,63}$'),
    tenant_id uuid NOT NULL,
    evidence_hash text NOT NULL CHECK (evidence_hash ~ '^sha256:[0-9a-f]{64}$'),
    relation text NOT NULL CHECK (relation IN ('collected_from', 'supports', 'derived_from', 'attached_to')),
    target_type text NOT NULL CHECK (target_type ~ '^[a-z][a-z0-9_]{1,63}$'),
    target_id text NOT NULL CHECK (length(target_id) BETWEEN 1 AND 4096),
    recorded_at timestamptz NOT NULL,
    metadata jsonb NOT NULL,
    content_hash text NOT NULL CHECK (content_hash ~ '^sha256:[0-9a-f]{64}$'),
    CONSTRAINT evidence_reference_content_unique UNIQUE (tenant_id, content_hash),
    CONSTRAINT evidence_reference_evidence_fk
        FOREIGN KEY (tenant_id, evidence_hash)
        REFERENCES ccm_ledger.evidence_object (tenant_id, content_hash)
        ON DELETE RESTRICT
);

CREATE INDEX evidence_reference_target_idx
    ON ccm_ledger.evidence_reference (tenant_id, target_type, target_id, recorded_at);

CREATE TABLE ccm_ledger.evidence_lifecycle_event (
    event_id text PRIMARY KEY CHECK (event_id ~ '^[a-z][a-z0-9_]{1,63}$'),
    tenant_id uuid NOT NULL,
    evidence_hash text NOT NULL CHECK (evidence_hash ~ '^sha256:[0-9a-f]{64}$'),
    sequence bigint NOT NULL CHECK (sequence >= 1),
    previous_event_hash text CHECK (previous_event_hash ~ '^sha256:[0-9a-f]{64}$'),
    action text NOT NULL CHECK (
        action IN ('retention_reviewed', 'hold_placed', 'hold_released', 'expired', 'purge_requested')
    ),
    occurred_at timestamptz NOT NULL,
    actor_class text NOT NULL CHECK (actor_class ~ '^[a-z][a-z0-9_]{1,63}$'),
    reason text NOT NULL CHECK (length(reason) BETWEEN 1 AND 4096),
    event_hash text NOT NULL CHECK (event_hash ~ '^sha256:[0-9a-f]{64}$'),
    CONSTRAINT lifecycle_event_sequence_unique UNIQUE (tenant_id, evidence_hash, sequence),
    CONSTRAINT lifecycle_event_hash_unique UNIQUE (tenant_id, evidence_hash, event_hash),
    CONSTRAINT lifecycle_event_genesis_shape CHECK (
        (sequence = 1 AND previous_event_hash IS NULL)
        OR (sequence > 1 AND previous_event_hash IS NOT NULL)
    ),
    CONSTRAINT lifecycle_event_evidence_fk
        FOREIGN KEY (tenant_id, evidence_hash)
        REFERENCES ccm_ledger.evidence_object (tenant_id, content_hash)
        ON DELETE RESTRICT
);

CREATE INDEX evidence_lifecycle_event_order_idx
    ON ccm_ledger.evidence_lifecycle_event (tenant_id, evidence_hash, sequence);

CREATE TABLE ccm_ledger.audit_journal_entry (
    entry_id text PRIMARY KEY CHECK (entry_id ~ '^[a-z][a-z0-9_]{1,63}$'),
    tenant_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence >= 1),
    previous_entry_hash text CHECK (previous_entry_hash ~ '^sha256:[0-9a-f]{64}$'),
    event_type text NOT NULL CHECK (
        event_type IN (
            'evidence_recorded',
            'reference_recorded',
            'lifecycle_recorded',
            'integrity_verified',
            'retention_reviewed'
        )
    ),
    actor_class text NOT NULL CHECK (actor_class ~ '^[a-z][a-z0-9_]{1,63}$'),
    occurred_at timestamptz NOT NULL,
    event_payload jsonb NOT NULL,
    entry_hash text NOT NULL CHECK (entry_hash ~ '^sha256:[0-9a-f]{64}$'),
    CONSTRAINT audit_journal_sequence_unique UNIQUE (tenant_id, sequence),
    CONSTRAINT audit_journal_hash_unique UNIQUE (tenant_id, entry_hash),
    CONSTRAINT audit_journal_genesis_shape CHECK (
        (sequence = 1 AND previous_entry_hash IS NULL)
        OR (sequence > 1 AND previous_entry_hash IS NOT NULL)
    )
);

CREATE INDEX audit_journal_tenant_sequence_idx
    ON ccm_ledger.audit_journal_entry (tenant_id, sequence);

CREATE OR REPLACE FUNCTION ccm_ledger.reject_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'ccm-ledger append-only relation % cannot be %', TG_TABLE_NAME, TG_OP;
END;
$$;

CREATE TRIGGER evidence_object_reject_mutation
    BEFORE UPDATE OR DELETE ON ccm_ledger.evidence_object
    FOR EACH ROW EXECUTE FUNCTION ccm_ledger.reject_mutation();

CREATE TRIGGER evidence_reference_reject_mutation
    BEFORE UPDATE OR DELETE ON ccm_ledger.evidence_reference
    FOR EACH ROW EXECUTE FUNCTION ccm_ledger.reject_mutation();

CREATE TRIGGER evidence_lifecycle_event_reject_mutation
    BEFORE UPDATE OR DELETE ON ccm_ledger.evidence_lifecycle_event
    FOR EACH ROW EXECUTE FUNCTION ccm_ledger.reject_mutation();

CREATE TRIGGER audit_journal_entry_reject_mutation
    BEFORE UPDATE OR DELETE ON ccm_ledger.audit_journal_entry
    FOR EACH ROW EXECUTE FUNCTION ccm_ledger.reject_mutation();

ALTER TABLE ccm_ledger.evidence_object ENABLE ROW LEVEL SECURITY;
ALTER TABLE ccm_ledger.evidence_reference ENABLE ROW LEVEL SECURITY;
ALTER TABLE ccm_ledger.evidence_lifecycle_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE ccm_ledger.audit_journal_entry ENABLE ROW LEVEL SECURITY;

COMMIT;
