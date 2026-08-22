from __future__ import annotations

import json
from pathlib import Path

import pytest

from ccm_ledger.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_cli_verifies_journal_and_lists_retention_candidates(
    capsys: pytest.CaptureFixture[str],
) -> None:
    journal = ROOT / "fixtures" / "audit-journal.json"
    assert main(["verify-journal", str(journal)]) == 0
    assert json.loads(capsys.readouterr().out)["code"] == "valid"
    assert (
        main(
            [
                "retention-candidates",
                str(ROOT / "fixtures" / "evidence.json"),
                str(ROOT / "fixtures" / "lifecycle-events.json"),
                "--as-of",
                "2027-01-01T00:00:00Z",
            ]
        )
        == 0
    )
    output = json.loads(capsys.readouterr().out)
    assert output["candidates"][0]["state"] == "on_hold"


def test_cli_rejects_malformed_input_and_artifact_inventory_is_complete(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{", encoding="utf-8")
    assert main(["verify-journal", str(malformed)]) == 2
    assert json.loads(capsys.readouterr().out)["valid"] is False
    not_array = tmp_path / "not-array.json"
    not_array.write_text("{}", encoding="utf-8")
    assert main(["verify-journal", str(not_array)]) == 2
    assert json.loads(capsys.readouterr().out)["valid"] is False
    schemas = ROOT / "schemas" / "v1"
    assert {item.name for item in schemas.glob("*.schema.json")} == {
        "evidence-object.schema.json",
        "evidence-reference.schema.json",
        "journal-entry.schema.json",
        "journal-verification.schema.json",
        "lifecycle-event.schema.json",
        "retention-candidate.schema.json",
    }
    manifest = json.loads((ROOT / "migrations" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["migrations"][0]["filename"] == "0001_initial.sql"
