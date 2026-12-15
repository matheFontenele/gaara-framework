# RELEASE — GAARA Framework (experimental MVP)

> Fase 7 of [`docs/ROADMAP.md`](ROADMAP.md). This is an **experimental MVP**: it is
> published to PyPI, but there is no hosted backend and the APIs may still change.
> **Linux, macOS and Windows (experimental)**.

## Build locally

```bash
python -m build
```

Requires `build` (`pip install build`). Output lands in `dist/`:

- `gaara_framework-0.2.0-py3-none-any.whl` — the **wheel** (runtime + pack):
  it ships `src/gaara/**` plus the starter pack bundled under
  `gaara/_packages/{agents,skills,profiles}`, so `builtin/*` components and the
  shipped profile are present in a plain wheel install.
- `gaara_framework-0.2.0.tar.gz` — the **sdist** (self-contained): it includes
  `src/`, `packages/`, `docs/`, `tests/`, `schemas/`, `pyproject.toml`,
  `README.md`, `CHANGELOG.md`. Installing from the sdist gives you the builtin
  starter pack on disk.

Version is single-sourced from `src/gaara/__init__.py` (`[tool.hatch.version]`).

## Install

```bash
pipx install gaara-framework     # recommended
uv tool install gaara-framework  # alternative
```

From a locally built artifact:

```bash
pip install dist/gaara_framework-0.2.0-py3-none-any.whl
# or install from the sdist:
pip install dist/gaara_framework-0.2.0.tar.gz
```

The console entry point is `gaara` (`gaara.cli:main`). The wheel bundles the starter
pack under `gaara/_packages/{agents,skills,profiles}`, so a plain wheel install already
has the `builtin/*` components and the shipped profile.

## Publish (PyPI)

Publishing uses **OIDC trusted publishing** from GitHub Actions — no stored token. The
workflow is [`.github/workflows/release.yml`](../.github/workflows/release.yml).

One-time setup: on PyPI and TestPyPI, add a **trusted publisher** for the project
`gaara-framework` with owner `matheFontenele`, repository `gaara-framework`, workflow
`release.yml`, and the environment `pypi` (PyPI) or `testpypi` (TestPyPI).

Then:

1. **TestPyPI first.** Run the `Release` workflow via *Run workflow* with
   `target=testpypi` (the default). This builds and publishes to TestPyPI.
2. **PyPI.** Push an annotated tag `v0.2.0` (a non-prerelease tag — a tag containing
   `-` is skipped). The workflow builds and publishes to PyPI.

Manual fallback (no CI): build, then upload with `twine` and a PyPI API token exported
as `TWINE_USERNAME`/`TWINE_PASSWORD`:

```bash
python -m build
twine upload dist/*
```

## Version bump

1. Edit `__version__` in `src/gaara/__init__.py`.
2. Cut `CHANGELOG.md`: move the `Unreleased` entries under a new
   `## [X.Y.Z] - YYYY-MM-DD` heading.
3. Build (above) and publish, TestPyPI first then PyPI.

## Builtin pack and overrides

Builtin components resolve from the pack bundled in the wheel (`gaara/_packages`). To
use a custom/dev pack instead, point `GAARA_PACKAGES_HOME` at a directory with the same
layout (see `src/gaara/builtin.py`); the env var **overrides** the bundled root:

```bash
export GAARA_PACKAGES_HOME="<pack-dir>"
```

There is no repo-relative guessing: builtins always come from the bundled pack or the
explicit override dir.

## Host version (V2 vs V1)

GAARA targets **OpenCode V2** (`@opencode/cli`, tested on v2.2.0). The **V1** line
(`opencode-ai`, major `< 2`) silently ignores the `permissions` GAARA emits, so a
"read-only" agent still gets bash, file-edit and network access — install V2. `install`
and `doctor` probe the host (`GAARA_OPENCODE_BIN`, default `opencode`) and warn when it is
not V2; `--require-v2` fails closed (exit 2) instead.

## Limitations

- **macOS and Windows are experimental.** Linux is the primary supported platform; macOS
  and Windows are supported experimentally and may have rough edges.
- **Experimental MVP.** Published to PyPI (see [Publish](#publish-pypi)); the APIs may
  still change. No hosted backend or marketplace.
- The wheel ships the starter pack; `GAARA_PACKAGES_HOME` overrides the pack root
  (custom/dev pack).

## See also

- [`docs/ROADMAP.md`](ROADMAP.md) — Fase 7 (qualidade e release MVP).
- [`docs/PROJECT_SPEC.md`](PROJECT_SPEC.md) — §6 critério 24 (coverage in CI).
