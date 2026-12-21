"""F7: `init --starter` upgrades an existing install non-destructively.

Fresh temp HOME -> one command installs the starter bundle (20 builtins).
A user profile with customizations survives a re-run, the shipped starter
file is never rewritten, and the whole flow stays idempotent.
"""

from __future__ import annotations

import re
from pathlib import Path

from typer.testing import CliRunner

from gaara import profiles, registry
from gaara.cli import app

runner = CliRunner()

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"
SHIPPED_STARTER = PACKAGES / "profiles" / "starter.yaml"


def test_init_starter_upgrade_keeps_custom_profile(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    shipped_before = SHIPPED_STARTER.read_bytes()

    # 1. Fresh install: 10 agents + 10 skills registered, starter active.
    first = runner.invoke(app, ["init", "--starter"])
    assert first.exit_code == 0, first.stdout
    assert profiles.get_active(paths) == "starter"

    records = registry.list_components(paths)
    assert len(records) == 20
    assert sum(1 for c in records if c.kind == "agent") == 10
    assert sum(1 for c in records if c.kind == "skill") == 10

    starter = profiles.global_profile_path(paths, "starter")
    starter_text = starter.read_text(encoding="utf-8")
    audited = {c.id: c.audited_at for c in records}

    # 2. Re-run is idempotent: same profile content, nothing re-audited.
    second = runner.invoke(app, ["init", "--starter"])
    assert second.exit_code == 0, second.stdout
    assert starter.read_text(encoding="utf-8") == starter_text
    assert {c.id: c.audited_at for c in registry.list_components(paths)} == audited

    checked = runner.invoke(app, ["doctor"])
    assert checked.exit_code == 0, checked.stdout
    assert "problemas: 0" in re.sub(r"\s+", " ", checked.stdout)

    # 3. Personalize a user profile: development-team preset with one agent disabled.
    applied = runner.invoke(
        app, ["team", "apply", "development-team", "--name", "meu-dev", "--yes"]
    )
    assert applied.exit_code == 0, applied.stdout
    assert runner.invoke(app, ["profile", "use", "meu-dev"]).exit_code == 0
    disabled = runner.invoke(app, ["agent", "disable", "builtin/reviewer"])
    assert disabled.exit_code == 0, disabled.stdout

    custom = profiles.global_profile_path(paths, "meu-dev")
    custom_text = custom.read_text(encoding="utf-8")
    assert profiles.load_global(paths, "meu-dev").agents.get("builtin/reviewer") is None

    # 4. Re-run upgrade: custom profile content intact, still present.
    third = runner.invoke(app, ["init", "--starter"])
    assert third.exit_code == 0, third.stdout
    assert custom.is_file()
    assert custom.read_text(encoding="utf-8") == custom_text
    assert profiles.load_global(paths, "meu-dev").agents.get("builtin/reviewer") is None

    # 5. The shipped starter file stays byte-identical across the whole test.
    assert SHIPPED_STARTER.read_bytes() == shipped_before
