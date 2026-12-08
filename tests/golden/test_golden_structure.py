"""Structural validation of golden scenarios (deterministic CI, never calls an LLM).

The LLM suite is run on demand (see docs/GAARA_MIGRATION.md §4.2). What CI guarantees
here is that every scenario is well-formed, references real fixtures, and carries a
rubric with unambiguous weights and critical criteria.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

jsonschema = pytest.importorskip("jsonschema")

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "schemas" / "golden_scenario.schema.json"
SCENARIO_DIR = ROOT / "tests" / "golden" / "scenarios"

SCENARIOS = sorted(SCENARIO_DIR.glob("*.yaml"))
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def test_scenarios_exist() -> None:
    assert SCENARIOS, f"no scenarios found under {SCENARIO_DIR}"


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_scenario_matches_schema(path: Path) -> None:
    data = load(path)
    jsonschema.validate(instance=data, schema=SCHEMA)
    assert data["id"] == path.stem, "scenario id must match its file name"


def test_scenario_ids_unique() -> None:
    ids = [load(path)["id"] for path in SCENARIOS]
    assert len(ids) == len(set(ids)), f"duplicate scenario ids: {ids}"


def test_every_scenario_has_a_critical_criterion() -> None:
    for path in SCENARIOS:
        rubric = load(path)["rubric"]
        assert any(item["critical"] for item in rubric), f"{path.name}: no critical criterion"


def test_rubric_weights_sum_to_100() -> None:
    for path in SCENARIOS:
        data = load(path)
        total = sum(item["weight"] for item in data["rubric"])
        assert total == 100, f"{path.name}: rubric weights sum to {total}, expected 100"
        criterion_ids = [item["id"] for item in data["rubric"]]
        assert len(criterion_ids) == len(set(criterion_ids)), f"{path.name}: duplicate rubric ids"


def test_referenced_fixtures_exist_and_are_local() -> None:
    fixtures_root = (ROOT / "tests" / "fixtures").resolve()
    for path in SCENARIOS:
        for relative in load(path)["input"]["paths"]:
            target = (ROOT / relative).resolve()
            assert target.is_file(), f"{path.name}: fixture not found: {relative}"
            assert target.is_relative_to(fixtures_root), (
                f"{path.name}: fixture must live under tests/fixtures: {relative}"
            )


def test_target_skill_ids_are_well_formed() -> None:
    for path in SCENARIOS:
        skill = load(path)["target_skill"]
        origin, slug = skill.split("/", 1)
        assert origin in {"builtin", "local"}
        assert slug == slug.lower() and " " not in slug
