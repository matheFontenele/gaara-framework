"""Project trust gate (docs/SPEC.md §13, docs/SECURITY_MODEL.md §4)."""

from __future__ import annotations

from pathlib import Path

from conftest import make_symlink
from typer.testing import CliRunner

from gaara import discovery, trust
from gaara.cli import app
from gaara.paths import Paths


def _project(tmp_path: Path, *, with_skill: bool = True) -> Path:
    project = tmp_path / "proj"
    project.mkdir()
    if with_skill:
        skill = project / ".gaara" / "skills" / "local-skill"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("# Local Skill\n", encoding="utf-8")
    return project


def _set_remote(project: Path, url: str) -> None:
    git = project / ".git"
    git.mkdir(exist_ok=True)
    (git / "config").write_text(f'[remote "origin"]\n\turl = {url}\n', encoding="utf-8")


def test_project_untrusted_by_default(paths: Paths, tmp_path: Path) -> None:
    project = _project(tmp_path)

    result = discovery.discover(paths, project)
    assert all(candidate.scope.value != "project" for candidate in result.candidates)
    assert any(issue.code == "project_untrusted" for issue in result.issues)
    assert trust.is_trusted(paths, project) is False


def test_trust_gate_reveals_components(paths: Paths, tmp_path: Path) -> None:
    project = _project(tmp_path)
    trust.trust(paths, project)

    result = discovery.discover(paths, project)
    ids = {candidate.id for candidate in result.candidates}
    assert "local/local-skill" in ids
    assert not any(issue.code == "project_untrusted" for issue in result.issues)


def test_trust_does_not_approve_components(paths: Paths, tmp_path: Path) -> None:
    from gaara import registry

    project = _project(tmp_path)
    trust.trust(paths, project)

    # Discovery surfaces the candidate, but nothing is registered or enabled.
    assert registry.load(paths, "local/local-skill") is None
    result = discovery.discover(paths, project)
    candidate = result.get("local/local-skill")
    assert candidate is not None
    record = registry.from_candidate(candidate)
    assert record.digest is None
    assert record.audit_status == "not_audited"


def test_gaara_symlink_is_rejected(paths: Paths, tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    real = tmp_path / "real"
    (real / "skills" / "s").mkdir(parents=True)
    (real / "skills" / "s" / "SKILL.md").write_text("# S\n", encoding="utf-8")
    make_symlink(project / ".gaara", real, target_is_directory=True)

    trust.trust(paths, project)
    result = discovery.discover(paths, project)
    assert any(issue.code == "project_config_symlink" for issue in result.issues)
    assert all(candidate.scope.value != "project" for candidate in result.candidates)


def test_identity_change_requires_re_trust(paths: Paths, tmp_path: Path) -> None:
    project = _project(tmp_path, with_skill=False)
    entry = trust.trust(paths, project)
    assert trust.is_trusted(paths, project) is True

    _set_remote(project, "https://example.com/other.git")
    state = trust.status(paths, project)
    assert state["trusted"] is False
    assert state["requires_re_trust"] is True
    assert state["recorded_identity"] == entry.identity
    assert state["identity"] != entry.identity


def test_untrust_revokes_access(paths: Paths, tmp_path: Path) -> None:
    project = _project(tmp_path)
    trust.trust(paths, project)
    assert trust.untrust(paths, project) is True
    assert trust.is_trusted(paths, project) is False
    assert trust.untrust(paths, project) is False

    result = discovery.discover(paths, project)
    assert any(issue.code == "project_untrusted" for issue in result.issues)


def test_cli_trust_and_status_reject_gaara_symlink(paths: Paths, tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    external = tmp_path / "elsewhere"
    (external / "skills").mkdir(parents=True)
    make_symlink(project / ".gaara", external, target_is_directory=True)

    runner = CliRunner()
    trusted = runner.invoke(app, ["project", "trust", str(project), "--yes"])
    assert trusted.exit_code != 0, trusted.stdout
    assert "symlink" in trusted.stdout.lower()
    assert trust.load(paths) == []  # no trust entry written

    status = runner.invoke(app, ["project", "status", str(project)])
    assert status.exit_code != 0, status.stdout
    assert "symlink" in status.stdout.lower()
