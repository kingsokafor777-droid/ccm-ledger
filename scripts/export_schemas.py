"""Export stable JSON Schema documents for ccm-ledger public v1 contracts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ccm_ledger.journal import JournalEntry, JournalVerification
from ccm_ledger.models import EvidenceObject, EvidenceReference, LifecycleEvent
from ccm_ledger.retention import RetentionCandidate

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_ROOT = ROOT / "schemas" / "v1"
MODELS: dict[str, type[Any]] = {
    "evidence-object": EvidenceObject,
    "evidence-reference": EvidenceReference,
    "journal-entry": JournalEntry,
    "journal-verification": JournalVerification,
    "lifecycle-event": LifecycleEvent,
    "retention-candidate": RetentionCandidate,
}


def main() -> None:
    SCHEMA_ROOT.mkdir(parents=True, exist_ok=True)
    for name, model in MODELS.items():
        schema = json.dumps(
            model.model_json_schema(),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        (SCHEMA_ROOT / f"{name}.schema.json").write_text(schema + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
