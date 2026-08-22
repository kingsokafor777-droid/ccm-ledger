# ccm-ledger evidence persistence and integrity contract

## Purpose and boundary

`ccm-ledger` is the PostgreSQL persistence layer for continuous-control evidence. It owns relational schema migrations, content-addressed evidence records, immutable lifecycle and audit events, deterministic integrity verification, retention-candidate queries, and bounded expiry state. It does not collect cloud data, make framework conformance claims, execute retention deletion automatically, provision a database, manage credentials, host a service, or run a background process.

The v1 repository is intentionally testable without a running PostgreSQL daemon. Its pure Python models and journal verifier use fixed caller-supplied timestamps; migrations are tested as static, ordered, deterministic release artifacts. A deployer must apply the supplied migrations to PostgreSQL and attach operational scheduling, backups, role management, encrypted storage, and raw-evidence retention to its own environment.

## Data model

| Relation | Immutable data | Mutable data | Integrity boundary |
|---|---|---|---|
| `evidence_object` | content hash, canonical payload, object type, schema version, source provenance, observed time, retention policy | None | Hash is computed from `ccm-jcs/v1` canonical bytes before insert; duplicate content hashes are deduplicated per tenant. |
| `evidence_reference` | evidence hash, case/control/assessment association, reference metadata | None | References never rewrite an evidence object. |
| `evidence_lifecycle_event` | append-only expiry, hold, release, or retention-review observations | None | Effective state is derived from the ordered event stream; expiry never rewrites the evidence payload. |
| `audit_journal_entry` | sequence, previous hash, entry hash, event type, actor class, safe event payload | None | Hash-linked sequence is verified independently by code; no semantic assumption is delegated to an unreliable cross-row `CHECK`. |

## PostgreSQL design choices

Evidence metadata and safe payloads use `jsonb`, which validates JSON input and supports indexing; `jsonb` does not preserve object-key order or duplicate keys, so the content hash is calculated from canonical pre-insert bytes and stored separately rather than recalculated from database serialization. A GIN index is reserved for payload containment search, while content hashes and tenant/scope/date keys use B-tree indexes. [1]

Primary keys, foreign keys, uniqueness, `NOT NULL`, and row-local `CHECK` constraints protect structural integrity. PostgreSQL documents that `CHECK` constraints must be treated as immutable and should not enforce cross-row/table rules; journal-head and chain rules therefore use a serialized append operation plus an independent verifier, not a time-dependent or cross-row `CHECK`. [2]

The migration enables row-level security on tenant-bearing relations but ships no permissive application role policy. PostgreSQL’s default-deny behavior when row security is enabled without a matching policy is useful for preventing accidental access before a deployer configures least-privilege roles. Owners and roles that bypass RLS require separate production-role discipline and are explicitly outside v1’s offline test guarantees. [3]

## Retention and expiry

`retention_until` and optional `expires_at` are immutable evidence attributes. An explicit caller-supplied `as_of` time produces retention candidates; an expiry operation appends an `expired` lifecycle event. Neither mechanism performs deletion. Legal hold and release are also append-only lifecycle events. Physical purge requires a separate authorized operational workflow and must retain a final purge-audit event; automatic deletion is intentionally out of scope.

> An expired evidence record is not erased or invalidated. It remains integrity-verifiable and its lifecycle state is visible to downstream assessment/audit components.

## Non-negotiable rules

1. No timestamps are read from a local clock in deterministic core logic; all observable times are inputs.
2. No evidence payload, evidence hash, evidence reference, lifecycle event, or audit entry may be updated or deleted through the application role.
3. No secret values, credentials, bearer tokens, cloud events, raw keys, certificates, or storage bytes belong in public fixtures.
4. Hash verification is deterministic and application-level; storage success does not itself prove evidence authenticity, collection completeness, or compliance.
5. PostgreSQL deployment hardening—TLS, backups, role credentials, extension policy, RLS policy, replication, and retention execution—is the deployer’s responsibility and is not implied by this source release.

## References

[1] [PostgreSQL 18 Documentation, *JSON Types*](https://www.postgresql.org/docs/current/datatype-json.html)

[2] [PostgreSQL 18 Documentation, *Constraints*](https://www.postgresql.org/docs/current/ddl-constraints.html)

[3] [PostgreSQL 18 Documentation, *Row Security Policies*](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

[4] [PostgreSQL 18 Documentation, *Generated Columns*](https://www.postgresql.org/docs/current/ddl-generated-columns.html)
