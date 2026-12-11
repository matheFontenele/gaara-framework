"""The profile is the single source of truth for ``enabled`` (docs/SPEC.md §8/§11).

Covers: ``enable``/``disable`` writing the active profile (not the store), a legacy
store ``enabled`` key being ignored, ``list --json`` reading the profile, install
requiring a snapshot+approval, the ``delegates_to`` severity matrix, and agreement
between ``validate``/``list``/``install`` after a mix of toggles.
"""

from __future__ import annotations

import json

import pytest
import yaml
from conftest import write_agent, write_skill
from typer.testing import CliRunner

from gaara import profiles, registry, resolver
from gaara.cli import app
from gaara.paths import Paths, opencode_config_dir

runner = CliRunner()

AGENT_SLUG = "alpha"
AGENT_ID = f"local/{AGENT_SLUG}"
SKILL_SLUG = "tool"
SKILL_ID = f"local/{SKILL_SLUG}"


def _agent_yaml(delegates: list[str] | None = None) -> str:
    lines = [
        "schema_version: 1",
        "name: Alpha",
        "description: agente de teste",
        "prompt: PROMPT.md",
        "tags: [implementation]",
    ]
    if delegates:
        lines.append("routing:")
        lines.append(f"  delegates_to: [{', '.join(delegates)}]")
    return "\n".join(lines) + "\n"


def _drop_components(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    write_skill(paths.skills_dir / SKILL_SLUG)


def _write_profile(
    paths: Paths,
    *,
    agents: dict[str, bool] | None = None,
    skills: dict[str, bool] | None = None,
) -> None:
    lines = ["schema_version: 1", "profile:", "  name: default", "  host: opencode"]
    if agents:
        lines.append("agents:")
        lines += [f"  {cid}: {{enabled: {str(on).lower()}}}" for cid, on in agents.items()]
    if skills:
        lines.append("skills:")
        lines += [f"  {cid}: {{enabled: {str(on).lower()}}}" for cid, on in skills.items()]
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "default.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _profile_raw(paths: Paths) -> dict:
    return yaml.safe_load((paths.config / "profiles" / "default.yaml").read_text(encoding="utf-8"))


def _profile_enabled(paths: Paths) -> set[str]:
    effective = resolver.resolve(paths, profile=profiles.get_active(paths))
    return {
        cid for mapping in (effective.agents, effective.skills) for cid, on in mapping.items() if on
    }


def _store_path(paths: Paths, component_id: str) -> str:
    return (paths.components_dir / f"{component_id.replace('/', '__')}.json").read_text(
        encoding="utf-8"
    )


def _installed_set(paths: Paths, kinds: dict[str, str]) -> set[str]:
    host = opencode_config_dir()
    found: set[str] = set()
    for cid, kind in kinds.items():
        slug = cid.partition("/")[2]
        if kind == "agent":
            present = (host / "agents" / f"gaara-local-{slug}.md").is_file()
        else:
            present = (host / "skills" / slug).is_dir() or (
                host / "skills" / f"gaara-local-{slug}"
            ).is_dir()
        if present:
            found.add(cid)
    return found


def test_enable_writes_profile_not_store(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    result = runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"])
    assert result.exit_code == 0, result.stdout

    assert _profile_raw(paths)["agents"][AGENT_ID] == {"enabled": True}
    assert '"enabled"' not in _store_path(paths, AGENT_ID)


def test_disable_flips_profile_toggle(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0

    result = runner.invoke(app, ["agent", "disable", AGENT_ID])
    assert result.exit_code == 0, result.stdout
    assert not _profile_raw(paths).get("agents", {}).get(AGENT_ID, {}).get("enabled", False)


def test_legacy_store_enabled_is_ignored(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    assert runner.invoke(app, ["agent", "add", str(paths.agents_dir / AGENT_SLUG)]).exit_code == 0

    path = paths.components_dir / f"{AGENT_ID.replace('/', '__')}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["enabled"] = True
    path.write_text(json.dumps(payload), encoding="utf-8")

    record = registry.load(paths, AGENT_ID)
    assert record is not None  # legacy key tolerated, not a crash
    assert not hasattr(record, "enabled")
    assert registry.legacy_enabled(paths, AGENT_ID) is True

    rows = json.loads(runner.invoke(app, ["list", "--json"]).stdout)
    row = next(item for item in rows if item["id"] == AGENT_ID)
    assert row["enabled"] is False  # the profile, not the legacy flag, decides


def test_list_json_enabled_follows_profile(paths: Paths) -> None:
    _drop_components(paths)

    def enabled_now() -> bool:
        rows = json.loads(runner.invoke(app, ["list", "--json"]).stdout)
        return next(item for item in rows if item["id"] == AGENT_ID)["enabled"]

    assert enabled_now() is False
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert enabled_now() is True
    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0
    assert enabled_now() is False


def test_install_requires_profile_enabled_and_snapshot(paths: Paths) -> None:
    enabled_slug, ghost_slug = "enabled-agent", "ghost-agent"
    enabled_id, ghost_id = f"local/{enabled_slug}", f"local/{ghost_slug}"
    write_agent(paths.agents_dir / enabled_slug, agent_yaml=_agent_yaml())
    write_agent(paths.agents_dir / ghost_slug, agent_yaml=_agent_yaml())  # drop-in, no snapshot

    assert runner.invoke(app, ["agent", "enable", enabled_id, "--yes"]).exit_code == 0
    # Enable the never-snapshotted agent directly in the profile.
    _write_profile(paths, agents={enabled_id: True, ghost_id: True})

    result = runner.invoke(app, ["install"])
    assert result.exit_code == 0, result.stdout
    kinds = {enabled_id: "agent", ghost_id: "agent"}
    assert _installed_set(paths, kinds) == {enabled_id}


def test_delegates_to_unknown_is_fatal(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml(delegates=["local/ghost"]))
    _write_profile(paths, agents={AGENT_ID: True})

    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 2, result.stdout
    assert "delegates_to_missing" in result.stdout


def test_delegates_to_known_disabled_is_warning(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml(delegates=["local/callee"]))
    write_agent(paths.agents_dir / "callee", agent_yaml=_agent_yaml())
    _write_profile(paths, agents={AGENT_ID: True})

    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0, result.stdout
    assert "delegates_to_disabled" in result.stdout


def test_delegates_to_disabled_strict_is_fatal(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml(delegates=["local/callee"]))
    write_agent(paths.agents_dir / "callee", agent_yaml=_agent_yaml())
    _write_profile(paths, agents={AGENT_ID: True})

    result = runner.invoke(app, ["validate", "--strict"])
    assert result.exit_code != 0, result.stdout
    assert "delegates_to_disabled" in result.stdout


@pytest.mark.parametrize(
    ("commands", "expected"),
    [
        ([["agent", "enable", AGENT_ID, "--yes"]], {AGENT_ID}),
        (
            [
                ["agent", "enable", AGENT_ID, "--yes"],
                ["agent", "disable", AGENT_ID],
            ],
            set(),
        ),
        (
            [
                ["agent", "enable", AGENT_ID, "--yes"],
                ["skill", "enable", SKILL_ID, "--yes"],
                ["skill", "assign", SKILL_ID, AGENT_ID],
            ],
            {AGENT_ID, SKILL_ID},
        ),
        (
            [
                ["agent", "enable", AGENT_ID, "--yes"],
                ["agent", "model", "set", AGENT_ID, "acme/one"],
                ["agent", "model", "reset", AGENT_ID],
            ],
            {AGENT_ID},
        ),
        (
            [
                ["profile", "create", "team"],
                ["profile", "use", "team"],
                ["agent", "enable", AGENT_ID, "--yes"],
            ],
            {AGENT_ID},
        ),
    ],
)
def test_enabled_source_agreement(
    paths: Paths, commands: list[list[str]], expected: set[str]
) -> None:
    _drop_components(paths)
    for command in commands:
        result = runner.invoke(app, command)
        assert result.exit_code == 0, (command, result.stdout)

    assert _profile_enabled(paths) == expected

    validated = runner.invoke(app, ["validate"])
    assert validated.exit_code == 0, validated.stdout

    rows = json.loads(runner.invoke(app, ["list", "--json"]).stdout)
    assert {row["id"] for row in rows if row["enabled"]} == expected

    installed = runner.invoke(app, ["install"])
    assert installed.exit_code == 0, installed.stdout
    assert _installed_set(paths, {AGENT_ID: "agent", SKILL_ID: "skill"}) == expected
