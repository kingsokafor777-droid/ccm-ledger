# ccm-ledger

`ccm-ledger` provides PostgreSQL schema migrations, content-addressed evidence and reference contracts, append-only lifecycle events, tenant-scoped hash-linked audit journals, deterministic integrity verification, and retention-candidate derivation for the CCM platform. The core library has no database driver, network client, credential discovery, cloud SDK, background worker, or local-clock dependency; PostgreSQL access is injected through a narrow parameterized-command interface.

> **Scope boundary:** ccm-ledger is a persistence contract and integrity layer. It does not provision PostgreSQL, retain raw evidence bytes, collect cloud data, schedule deletion, manage database credentials, guarantee backup/replication, make an audit opinion, or certify framework conformance.

## Contract surface

| Contract | Responsibility |
|---|---|
| `EvidenceObject` | Immutable safe evidence metadata/payload with tenant-scoped content hash and deterministic identity. |
| `EvidenceReference` | Immutable relationship between stored evidence and another CCM subject. |
| `LifecycleEvent` | Ordered evidence hold, release, expiry, review, or purge-request observation. |
| `JournalEntry` | Tenant-scoped hash-linked audit event with independent deterministic verification. |
| `retention_candidates()` | Caller-time-based review candidates; it never deletes records or schedules a purge. |
| `migrations/0001_initial.sql` | PostgreSQL schema, local structural constraints, default-deny RLS enablement, indexes, and update/delete rejection triggers. |

## Local workflow

```bash
python -m pip install -r requirements-dev.txt
python -m pip install -e .
python scripts/build_fixtures.py
python scripts/export_schemas.py
python scripts/check_migrations.py
ruff check .
ruff format --check .
mypy src
pytest
ccm-ledger verify-journal fixtures/audit-journal.json
ccm-ledger retention-candidates fixtures/evidence.json fixtures/lifecycle-events.json --as-of 2027-01-01T00:00:00Z
```

## PostgreSQL deployment boundary

The migration uses `jsonb` for valid, queryable safe payloads, while canonical hashes are calculated before persistence because `jsonb` normalizes object key order and duplicate keys. PostgreSQL structural constraints protect row-local conditions; the hash-chain verifier protects cross-row journal semantics because PostgreSQL advises against using `CHECK` constraints for cross-row/table invariants. Tenant-bearing tables enable RLS with no permissive application policy, yielding default deny until a deployer installs its least-privilege policy. [1] [2] [3]

## Security

Report vulnerabilities privately through GitHub Security Advisories. Never submit PostgreSQL connection strings, passwords, TLS private keys, access tokens, raw cloud snapshots, customer evidence payloads, audit exports, or database backups in public issues.

## License

Apache-2.0. See [LICENSE](LICENSE).

## References

[1] [PostgreSQL 18 Documentation, *JSON Types*](https://www.postgresql.org/docs/current/datatype-json.html)

[2] [PostgreSQL 18 Documentation, *Constraints*](https://www.postgresql.org/docs/current/ddl-constraints.html)

[3] [PostgreSQL 18 Documentation, *Row Security Policies*](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
