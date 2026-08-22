"""Local-only verification CLI for ccm-ledger contracts and retention candidates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from .journal import JournalEntry, verify_journal
from .models import EvidenceObject, LifecycleEvent
from .retention import retention_candidates

T = TypeVar("T", bound=BaseModel)


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid JSON from {path}") from exc


def _validate_model(model: type[T], source: Any) -> T:
    try:
        return model.model_validate_json(json.dumps(source))
    except ValidationError as exc:
        raise ValueError(exc.json()) from exc


def _validate_models(model: type[T], source: Any) -> tuple[T, ...]:
    if not isinstance(source, list):
        raise ValueError("expected a JSON array")
    return tuple(_validate_model(model, item) for item in source)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ccm-ledger",
        description="Verify sealed CCM ledger contracts and retention candidates offline.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    journal = commands.add_parser(
        "verify-journal", help="Verify a hash-linked audit journal JSON array."
    )
    journal.add_argument("journal", type=Path)
    retention = commands.add_parser(
        "retention-candidates",
        help="List evidence due for retention review at a supplied UTC time without deletion.",
    )
    retention.add_argument("evidence", type=Path)
    retention.add_argument("lifecycle_events", type=Path)
    retention.add_argument("--as-of", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "verify-journal":
            entries = _validate_models(JournalEntry, _load_json(args.journal))
            result = verify_journal(entries)
            payload: dict[str, Any] = result.model_dump(mode="json")
            exit_code = 0 if result.valid else 2
        else:
            evidence = _validate_models(EvidenceObject, _load_json(args.evidence))
            events = _validate_models(LifecycleEvent, _load_json(args.lifecycle_events))
            candidates = retention_candidates(evidence, events, as_of=args.as_of)
            payload = {"candidates": [item.model_dump(mode="json") for item in candidates]}
            exit_code = 0
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        return exit_code
    except ValueError as exc:
        print(
            json.dumps({"valid": False, "error": str(exc)}, sort_keys=True, separators=(",", ":"))
        )
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
