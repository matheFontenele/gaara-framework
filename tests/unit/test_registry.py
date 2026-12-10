from __future__ import annotations

from gaara.registry import match_ref


def test_exact_id_wins() -> None:
    ids = ["builtin/orchestrator", "local/orchestrator"]
    assert match_ref("builtin/orchestrator", ids) == ["builtin/orchestrator"]


def test_unique_slug_resolves() -> None:
    assert match_ref("orchestrator", ["builtin/orchestrator", "local/explorer"]) == [
        "builtin/orchestrator"
    ]


def test_ambiguous_slug_returns_all_matches() -> None:
    ids = ["builtin/orchestrator", "local/orchestrator", "local/explorer"]
    assert match_ref("orchestrator", ids) == ["builtin/orchestrator", "local/orchestrator"]


def test_unknown_returns_empty() -> None:
    assert match_ref("nope", ["builtin/orchestrator"]) == []


def test_slug_only_matches_full_segment() -> None:
    # A partial tail ('rator') is not a slug match.
    assert match_ref("rator", ["builtin/orchestrator"]) == []
