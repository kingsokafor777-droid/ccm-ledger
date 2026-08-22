# Contributing

Contributions must preserve ccm-ledger’s deterministic integrity and offline release boundary. A public semantic change requires compatibility review, migration review, fixture/schema regeneration, positive and negative tests, and a complete local quality run.

Do not add credential discovery, direct PostgreSQL connection setup, network clients, cloud SDKs, background tasks, random identifiers, local-clock reads, raw customer evidence, automatic deletion, or compliance conclusions. Run `ruff check .`, `ruff format --check .`, `mypy src`, `pytest`, `python scripts/check_migrations.py`, and `make package-check` before submitting a pull request.
