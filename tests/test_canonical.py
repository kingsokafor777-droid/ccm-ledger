from __future__ import annotations

import pytest

from ccm_ledger.canonical import (
    CanonicalizationError,
    canonical_json,
    require_digest,
    sha256_digest,
    stable_identifier,
)


def test_canonical_json_sorts_equivalent_structures_and_hashes_them_stably() -> None:
    first = {"z": [{"b": 2, "a": 1}], "a": True}
    second = {"a": True, "z": [{"a": 1, "b": 2}]}
    assert canonical_json(first) == b'{"a":true,"z":[{"a":1,"b":2}]}'
    assert sha256_digest(first) == sha256_digest(second)


@pytest.mark.parametrize("value", [1.5, float("nan"), {"bytes": b"value"}, {1: "key"}])
def test_canonical_json_rejects_unsupported_values(value: object) -> None:
    with pytest.raises(CanonicalizationError):
        canonical_json(value)


def test_digest_identifier_and_unicode_boundaries_are_strict() -> None:
    assert canonical_json(None) == b"null"
    with pytest.raises(CanonicalizationError):
        canonical_json(9_007_199_254_740_992)
    with pytest.raises(CanonicalizationError):
        canonical_json({"name": "\ud800"})
    with pytest.raises(CanonicalizationError):
        require_digest("sha256:invalid")
    assert stable_identifier("evidence", {"hash": "sha256:" + ("a" * 64)}) == stable_identifier(
        "evidence", {"hash": "sha256:" + ("a" * 64)}
    )
    with pytest.raises(CanonicalizationError):
        stable_identifier("BadPrefix", {"hash": "sha256:" + ("a" * 64)})
    with pytest.raises(CanonicalizationError):
        stable_identifier("evidence", {"hash": "sha256:" + ("a" * 64)}, length=9)
