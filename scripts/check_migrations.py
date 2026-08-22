"""Statically validate ordered ccm-ledger PostgreSQL migrations and their hash manifest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"
REQUIRED_SNIPPETS = (
    "CREATE SCHEMA IF NOT EXISTS ccm_ledger",
    "CREATE TABLE ccm_ledger.evidence_object",
    "CREATE TABLE ccm_ledger.evidence_reference",
    "CREATE TABLE ccm_ledger.evidence_lifecycle_event",
    "CREATE TABLE ccm_ledger.audit_journal_entry",
    "CREATE OR REPLACE FUNCTION ccm_ledger.reject_mutation()",
    "ALTER TABLE ccm_ledger.evidence_object ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE ccm_ledger.audit_journal_entry ENABLE ROW LEVEL SECURITY",
)


def main() -> None:
    migration_paths = sorted(MIGRATIONS.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    if not migration_paths:
        raise SystemExit("no ordered migrations found")
    versions = [int(path.name.split("_", maxsplit=1)[0]) for path in migration_paths]
    if versions != list(range(1, len(versions) + 1)):
        raise SystemExit(f"migration versions must be contiguous from one: {versions}")
    first = migration_paths[0].read_text(encoding="utf-8")
    if not first.lstrip().startswith("BEGIN;") or not first.rstrip().endswith("COMMIT;"):
        raise SystemExit("initial migration must be explicitly transactional")
    missing = [snippet for snippet in REQUIRED_SNIPPETS if snippet not in first]
    if missing:
        raise SystemExit(f"initial migration missing required controls: {missing}")
    manifest = json.loads((MIGRATIONS / "manifest.json").read_text(encoding="utf-8"))
    records = manifest.get("migrations")
    if not isinstance(records, list) or len(records) != len(migration_paths):
        raise SystemExit("migration manifest does not match migration inventory")
    expected = {
        path.name: "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        for path in migration_paths
    }
    actual = {
        item.get("filename"): item.get("sha256") for item in records if isinstance(item, dict)
    }
    if actual != expected:
        raise SystemExit("migration manifest hashes do not match migration contents")
    print(f"VALID migrations={len(migration_paths)} manifest_entries={len(records)}")


if __name__ == "__main__":
    main()
