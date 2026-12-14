"""Policy limits and the monotonic merge (docs/SPEC.md §4.2, §8.3)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from gaara.models import Policy, PolicyLimits, ProfileModel

_CEILINGS = {
    "max_files": 500,
    "max_total_bytes": 26_214_400,
    "max_file_bytes": 5_242_880,
    "max_depth": 12,
}


def test_limits_default_to_ceilings() -> None:
    limits = PolicyLimits()
    for field, ceiling in _CEILINGS.items():
        assert getattr(limits, field) == ceiling


@pytest.mark.parametrize(
    ("field", "value"), [(name, ceiling + 1) for name, ceiling in _CEILINGS.items()]
)
def test_limits_reject_above_ceiling(field: str, value: int) -> None:
    with pytest.raises(ValidationError):
        PolicyLimits(**{field: value})


@pytest.mark.parametrize("field", list(_CEILINGS))
def test_limits_reject_below_floor(field: str) -> None:
    with pytest.raises(ValidationError):
        PolicyLimits(**{field: 0})


def test_policy_rejects_unknown_key() -> None:
    with pytest.raises(ValidationError):
        Policy(surprise=True)


def test_merge_tightens_without_relaxation() -> None:
    merged, relaxations = Policy.merge(
        Policy(),
        Policy(strict=True, limits=PolicyLimits(max_files=100, max_depth=4)),
    )
    assert merged.strict is True
    assert merged.scanner_enabled is True
    assert merged.limits.max_files == 100
    assert merged.limits.max_depth == 4
    assert relaxations == []


def test_merge_keeps_equal_values_without_relaxation() -> None:
    merged, relaxations = Policy.merge(
        Policy(limits=PolicyLimits(max_files=100)),
        Policy(limits=PolicyLimits(max_files=100)),
    )
    assert merged.limits.max_files == 100
    assert relaxations == []


def test_merge_is_most_restrictive_and_reports_relaxations() -> None:
    base = Policy(
        strict=True, scanner_enabled=True, limits=PolicyLimits(max_files=100, max_depth=6)
    )
    override = Policy(
        strict=False,
        scanner_enabled=False,
        limits=PolicyLimits(max_files=200, max_depth=12),
    )

    merged, relaxations = Policy.merge(base, override)

    assert merged.strict is True
    assert merged.scanner_enabled is True
    assert merged.limits.max_files == 100
    assert merged.limits.max_depth == 6
    assert len(relaxations) == 4
    assert any("strict" in message for message in relaxations)
    assert any("scanner" in message for message in relaxations)
    assert any("max_files" in message for message in relaxations)
    assert any("max_depth" in message for message in relaxations)


def test_profile_model_defaults() -> None:
    model = ProfileModel.model_validate(
        {"schema_version": 1, "profile": {"name": "default", "host": "opencode"}}
    )
    assert model.policy == Policy()
    assert model.agents == {}
    assert model.skills == {}
    assert model.assignments == {}
    assert model.models == {}


def test_profile_model_rejects_unknown_key() -> None:
    with pytest.raises(ValidationError):
        ProfileModel.model_validate(
            {"schema_version": 1, "profile": {"name": "default"}, "surprise": True}
        )


def test_profile_model_rejects_bad_component_key() -> None:
    with pytest.raises(ValidationError):
        ProfileModel.model_validate(
            {
                "schema_version": 1,
                "profile": {"name": "default"},
                "agents": {"NotAnId": {"enabled": True}},
            }
        )


def test_profile_model_rejects_bad_assignment_skill() -> None:
    with pytest.raises(ValidationError):
        ProfileModel.model_validate(
            {
                "schema_version": 1,
                "profile": {"name": "default"},
                "assignments": {"local/agent": {"skills": ["UPPER"]}},
            }
        )


def test_profile_model_rejects_bad_host() -> None:
    with pytest.raises(ValidationError):
        ProfileModel.model_validate(
            {"schema_version": 1, "profile": {"name": "default", "host": "Open Code"}}
        )


def test_profile_model_rejects_bad_profile_name() -> None:
    with pytest.raises(ValidationError):
        ProfileModel.model_validate({"schema_version": 1, "profile": {"name": "Not A Slug"}})


def test_profile_model_accepts_valid_models() -> None:
    model = ProfileModel.model_validate(
        {
            "schema_version": 1,
            "profile": {"name": "default"},
            "models": {
                "builtin/orchestrator": "provider-a/model-lite",
                "local/pesquisador": "openai/gpt-4o@2024-05-13",
            },
        }
    )
    assert model.models == {
        "builtin/orchestrator": "provider-a/model-lite",
        "local/pesquisador": "openai/gpt-4o@2024-05-13",
    }


@pytest.mark.parametrize("bad_key", ["orchestrator", "external/foo", "builtin/Bad", "builtin//x"])
def test_profile_model_rejects_bad_model_key(bad_key: str) -> None:
    with pytest.raises(ValidationError):
        ProfileModel.model_validate(
            {
                "schema_version": 1,
                "profile": {"name": "default"},
                "models": {bad_key: "provider-a/model-lite"},
            }
        )


@pytest.mark.parametrize("bad_model", ["model-lite", "provider-a/", "/x", "provider-a lite"])
def test_profile_model_rejects_bad_model_value(bad_model: str) -> None:
    with pytest.raises(ValidationError):
        ProfileModel.model_validate(
            {
                "schema_version": 1,
                "profile": {"name": "default"},
                "models": {"builtin/orchestrator": bad_model},
            }
        )
