"""Write a deterministic SHA-256 manifest for ordered PostgreSQL migration artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"


def main() -> None:
    records: list[dict[str, object]] = []
    for path in sorted(MIGRATIONS.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        version = int(path.name.split("_", maxsplit=1)[0])
        records.append(
            {
                "filename": path.name,
                "sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
                "version": version,
            }
        )
    output = {"migration_manifest_version": 1, "migrations": records}
    (MIGRATIONS / "manifest.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
