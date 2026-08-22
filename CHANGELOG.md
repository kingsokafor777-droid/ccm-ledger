# Changelog

## 0.1.1 — Schema stability correction

* Declared the permissive audit-event payload schema surface explicitly so generated JSON Schema artifacts remain stable across the supported pinned Pydantic environments.

## 0.1.0 — Initial source release

* Added strict `ccm.ledger/v1` evidence, reference, lifecycle, and audit-journal contracts with canonical content addressing and append-only hash verification.
* Added PostgreSQL migration assets for immutable evidence persistence, structural constraints, default-deny RLS enablement, indexing, and update/delete rejection triggers.
* Added deterministic retention-candidate derivation, local CLI, schemas, sealed synthetic fixtures, migration checks, and offline tests.
* Added strict quality gates, immutable-pinned CI and CodeQL automation, dependency-update policy, and wheel-content validation.
