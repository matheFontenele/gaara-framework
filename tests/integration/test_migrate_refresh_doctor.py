"""B3/B4/B6: legacy store migration, shipped-profile refresh, doctor divergence.

The profile is the source of truth for ``enabled``; this suite covers folding old
store ``enabled`` flags into it (``gaara migrate``), refreshing a global profile
from the shipped pack (``gaara profile refresh``) and the divergence checks added
to ``gaara doctor``.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import yaml
from conftest import write_agent, write_skill
from typer.testing import CliRunner

import gaara.cli as cli
from gaara import registry
from gaara.adapters import opencode
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"
SHIPPED_STARTER = PACKAGES / "profiles" / "starter.yaml"

AGENT_SLUG = "alpha"
AGENT_ID = f"local/{AGENT_SLUG}"
SKILL_SLUG = "tool"
SKILL_ID = f"local/{SKILL_SLUG}"


def _agent_yaml() -> str:
    return (
        "schema_version: 1\n"
        "name: Alpha\n"
        "description: agente de teste\n"
        "prompt: PROMPT.md\n"
        "tags: [implementation]\n"
    )


def _empty_profile(paths: Paths, name: str = "default") -> Path:
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.yaml"
    path.write_text(
        f"schema_version: 1\nprofile:\n  name: {name}\n  host: opencode\n", encoding="utf-8"
    )
    return path


def _write_profile(paths: Paths, name: str, body: str) -> Path:
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def _store_path(paths: Paths, component_id: str) -> Path:
    return paths.components_dir / f"{component_id.replace('/', '__')}.json"


def _seed_legacy_enabled(paths: Paths, component_id: str, directory: Path) -> None:
    """Import the component, then inject the legacy ``enabled: true`` key by hand."""
    result = runner.invoke(app, ["agent", "add", str(directory)])
    assert result.exit_code == 0, result.stdout
    path = _store_path(paths, component_id)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["enabled"] = True
    path.write_text(json.dumps(payload), encoding="utf-8")


# --- B3: gaara migrate ------------------------------------------------------


def test_migrate_dry_run_shows_diff_without_writing(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    _seed_legacy_enabled(paths, AGENT_ID, paths.agents_dir / AGENT_SLUG)
    profile_path = _empty_profile(paths)
    before = profile_path.read_text(encoding="utf-8")

    result = runner.invoke(app, ["migrate"])
    assert result.exit_code == 0, result.stdout
    assert AGENT_ID in result.stdout
    assert "dry-run" in result.stdout
    assert profile_path.read_text(encoding="utf-8") == before
    assert registry.legacy_enabled(paths, AGENT_ID) is True


def test_migrate_yes_enables_backs_up_and_strips_store(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    _seed_legacy_enabled(paths, AGENT_ID, paths.agents_dir / AGENT_SLUG)
    _empty_profile(paths)

    result = runner.invoke(app, ["migrate", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert "backup" in result.stdout

    profile = yaml.safe_load((paths.config / "profiles" / "default.yaml").read_text("utf-8"))
    assert profile["agents"][AGENT_ID] == {"enabled": True}

    backups = list((paths.config / "profiles").glob("default.yaml.*.bak"))
    assert backups, "profile backup not written"

    assert registry.legacy_enabled(paths, AGENT_ID) is None


def test_migrate_is_idempotent(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    _seed_legacy_enabled(paths, AGENT_ID, paths.agents_dir / AGENT_SLUG)
    _empty_profile(paths)

    assert runner.invoke(app, ["migrate", "--yes"]).exit_code == 0
    second = runner.invoke(app, ["migrate", "--yes"])
    assert second.exit_code == 0, second.stdout
    assert "nothing to migrate" in second.stdout


# --- B4: gaara profile refresh ----------------------------------------------


def test_profile_refresh_dry_run_lists_change(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    stale = "schema_version: 1\nprofile:\n  name: starter\n  host: opencode\n"
    target = _write_profile(paths, "starter", stale)

    result = runner.invoke(app, ["profile", "refresh", "starter"])
    assert result.exit_code == 0, result.stdout
    assert "dry-run" in result.stdout
    assert "starter" in result.stdout
    assert target.read_text(encoding="utf-8") == stale


def test_profile_refresh_yes_replaces_and_backs_up(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "starter", "# local edit\n")

    result = runner.invoke(app, ["profile", "refresh", "starter", "--yes"])
    assert result.exit_code == 0, result.stdout

    target = paths.config / "profiles" / "starter.yaml"
    assert target.read_text(encoding="utf-8") == SHIPPED_STARTER.read_text(encoding="utf-8")
    assert list((paths.config / "profiles").glob("starter.yaml.*.bak"))


def test_profile_refresh_decline_preserves(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    stale = "# local edit\n"
    target = _write_profile(paths, "starter", stale)

    class _Tty:
        def isatty(self) -> bool:
            return True

    monkeypatch.setattr(cli.sys, "stdin", _Tty())
    monkeypatch.setattr(cli.typer, "confirm", lambda *args, **kwargs: False)

    result = runner.invoke(app, ["profile", "refresh", "starter"])
    assert result.exit_code == 0, result.stdout
    assert target.read_text(encoding="utf-8") == stale


def test_profile_refresh_identical_is_noop(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "starter", SHIPPED_STARTER.read_text(encoding="utf-8"))

    result = runner.invoke(app, ["profile", "refresh", "starter"])
    assert result.exit_code == 0, result.stdout
    assert "already up to date" in result.stdout


def test_profile_refresh_unknown_shipped_profile_errors(paths: Paths) -> None:
    result = runner.invoke(app, ["profile", "refresh", "nope"])
    assert result.exit_code != 0
    assert "no shipped profile" in result.stdout


# --- B6: doctor divergence --------------------------------------------------


def test_doctor_consistent_reports_zero(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    write_skill(paths.skills_dir / SKILL_SLUG)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID]).exit_code == 0
    assert runner.invoke(app, ["install"]).exit_code == 0

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "problemas: 0" in result.stdout


def test_doctor_enabled_without_snapshot_is_divergence(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    _write_profile(
        paths,
        "default",
        "schema_version: 1\nprofile:\n  name: default\n  host: opencode\n"
        f"agents:\n  {AGENT_ID}: {{enabled: true}}\n",
    )

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "not snapshotted" in result.stdout
    assert "problemas: 0" not in result.stdout


def test_doctor_stale_shipped_profile_warns(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    stale = "schema_version: 1\nprofile:\n  name: starter\n  host: opencode\n"
    _write_profile(paths, "starter", stale)

    inactive = runner.invoke(app, ["doctor"])
    assert inactive.exit_code == 0, inactive.stdout
    assert "profile refresh starter" not in inactive.stdout

    assert runner.invoke(app, ["profile", "use", "starter"]).exit_code == 0
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "profile refresh starter" in result.stdout


def _host() -> Path:
    return Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])


def _install_skill(paths: Paths, slug: str, *, extra: str | None = None) -> Path:
    """Drop-in a skill, enable + install it; optionally add a second file."""
    directory = write_skill(paths.skills_dir / slug, body="# Skill\n")
    if extra is not None:
        (directory / extra).write_text("# extra\n", encoding="utf-8")
    assert runner.invoke(app, ["skill", "enable", f"local/{slug}", "--yes"]).exit_code == 0
    assert runner.invoke(app, ["install"]).exit_code == 0
    return directory


def test_doctor_drift_aggregates_per_component(paths: Paths) -> None:
    slug = "multi"
    _install_skill(paths, slug, extra="detalhe-extra.md")
    (_host() / "skills" / slug / "SKILL.md").write_text("# mutated\n", encoding="utf-8")

    aggregated = cli._aggregate_drift(paths, opencode.inspect(paths))
    rows = [row for row in aggregated if row["component_id"] == f"local/{slug}"]
    assert len(rows) == 1, rows
    assert rows[0]["state"] == "modified"
    assert rows[0]["files"] == 2

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "modificado" in result.stdout


def test_doctor_all_shows_ok_and_default_hides_it(paths: Paths) -> None:
    slug = "sazio"
    _install_skill(paths, slug)
    component_id = f"local/{slug}"

    default = runner.invoke(app, ["doctor"])
    assert default.exit_code == 0, default.stdout
    assert "nada divergente" in default.stdout

    shown = runner.invoke(app, ["doctor", "--all"])
    assert shown.exit_code == 0, shown.stdout
    assert "nada divergente" not in shown.stdout
    assert shown.stdout.count(component_id) > default.stdout.count(component_id)


def test_doctor_verbose_lists_per_file_rows(paths: Paths) -> None:
    slug = "detalhado"
    _install_skill(paths, slug, extra="detalhe-extra.md")

    verbose = runner.invoke(app, ["doctor", "--verbose"])
    assert verbose.exit_code == 0, verbose.stdout
    assert "detalhe-extra.md" in verbose.stdout
    assert "SKILL.md" in verbose.stdout

    # ``--files`` is an alias and the default (aggregated) view hides file names.
    assert "detalhe-extra.md" in runner.invoke(app, ["doctor", "--files"]).stdout
    assert "detalhe-extra.md" not in runner.invoke(app, ["doctor"]).stdout


def test_doctor_reports_problems_and_exit_code(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    _write_profile(
        paths,
        "default",
        "schema_version: 1\nprofile:\n  name: default\n  host: opencode\n"
        f"agents:\n  {AGENT_ID}: {{enabled: true}}\n",
    )

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "problemas:" in result.stdout
    assert "problemas: 0" not in result.stdout


# --- health score -----------------------------------------------------------


def test_health_band_and_score_boundaries() -> None:
    assert cli._health_band(100) == "saudável"
    assert cli._health_band(90) == "saudável"
    assert cli._health_band(89) == "atenção"
    assert cli._health_band(70) == "atenção"
    assert cli._health_band(69) == "crítico"
    assert cli._health_score(0) == 100
    assert cli._health_score(35) == 65
    assert cli._health_score(130) == 0


def test_doctor_health_score_is_100_on_clean_env(paths: Paths) -> None:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "saúde: 100/100 (saudável) · 0 problemas" in result.stdout


def test_doctor_health_score_drops_on_drift(paths: Paths) -> None:
    slug = "deriva"
    _install_skill(paths, slug)
    (_host() / "skills" / slug / "SKILL.md").write_text("# mutated\n", encoding="utf-8")

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "saúde: 90/100 (saudável) · 1 problemas" in result.stdout
    assert "problemas: 1" in result.stdout


def test_doctor_health_score_drops_on_divergence(paths: Paths) -> None:
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    _write_profile(
        paths,
        "default",
        "schema_version: 1\nprofile:\n  name: default\n  host: opencode\n"
        f"agents:\n  {AGENT_ID}: {{enabled: true}}\n",
    )

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "saúde: 90/100 (saudável) · 1 problemas" in result.stdout


def test_doctor_hosted_not_enabled_counts_and_drops_health(paths: Paths) -> None:
    slug = "hospedado"
    _install_skill(paths, slug)
    assert runner.invoke(app, ["skill", "disable", f"local/{slug}"]).exit_code == 0

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert (
        f"local/{slug}: still materialized in the host but no longer in the profile"
        in result.stdout
    )
    assert "`gaara install`" in result.stdout
    assert "problemas: 1" in result.stdout

    match = re.search(r"saúde: (\d+)/100", result.stdout)
    assert match is not None, result.stdout
    assert int(match.group(1)) < 100


def test_doctor_health_score_attention_band(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    # Starter is active so its shipped-profile divergence counts alongside the
    # enabled-but-not-snapshotted agent.
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_agent_yaml())
    _write_profile(
        paths,
        "starter",
        "schema_version: 1\nprofile:\n  name: starter\n  host: opencode\n"
        f"agents:\n  {AGENT_ID}: {{enabled: true}}\n",
    )
    assert runner.invoke(app, ["profile", "use", "starter"]).exit_code == 0

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "saúde: 85/100 (atenção) · 2 problemas" in result.stdout
