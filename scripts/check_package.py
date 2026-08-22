"""Verify ccm-ledger wheel contents include public code and exclude development artifacts."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
WHEELS = sorted((ROOT / "dist").glob("ccm_ledger-*.whl"))


def main() -> None:
    if len(WHEELS) != 1:
        raise SystemExit("expected exactly one ccm-ledger wheel")
    with ZipFile(WHEELS[0]) as archive:
        contents = set(archive.namelist())
    required = {
        "ccm_ledger/__init__.py",
        "ccm_ledger/canonical.py",
        "ccm_ledger/cli.py",
        "ccm_ledger/journal.py",
        "ccm_ledger/models.py",
        "ccm_ledger/repository.py",
        "ccm_ledger/retention.py",
    }
    missing = sorted(required - contents)
    prohibited_prefixes = ("tests/", "fixtures/", "migrations/", ".github/")
    prohibited = sorted(item for item in contents if item.startswith(prohibited_prefixes))
    if missing or prohibited:
        raise SystemExit(
            f"wheel content validation failed: missing={missing}, prohibited={prohibited}"
        )
    print(f"VALID wheel={WHEELS[0].name} files={len(contents)}")


if __name__ == "__main__":
    main()
