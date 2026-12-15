# RELEASE — GAARA Framework (local / experimental MVP)

> Fase 7 of [`docs/ROADMAP.md`](ROADMAP.md). This is an **experimental, local MVP**:
> no PyPI publication, no hosted backend, **Linux, macOS and Windows (experimental)**. Artifacts are built and
> installed by hand for evaluation.

## Build locally

```bash
python -m build
```

Requires `build` (`pip install build`). Output lands in `dist/`:

- `gaara_framework-0.1.0-py3-none-any.whl` — the **wheel** (runtime + pack):
  it ships `src/gaara/**` plus the starter pack bundled under
  `gaara/_packages/{agents,skills,profiles}`, so `builtin/*` components and the
  shipped profile are present in a plain wheel install.
- `gaara_framework-0.1.0.tar.gz` — the **sdist** (self-contained): it includes
  `src/`, `packages/`, `docs/`, `tests/`, `schemas/`, `pyproject.toml`,
  `README.md`, `CHANGELOG.md`. Installing from the sdist gives you the builtin
  starter pack on disk.

Version is single-sourced from `src/gaara/__init__.py` (`[tool.hatch.version]`).

## Install

```bash
pip install dist/gaara_framework-0.1.0-py3-none-any.whl
# or install from the sdist:
pip install dist/gaara_framework-0.1.0.tar.gz
```

The console entry point is `gaara` (`gaara.cli:main`). The wheel bundles the starter
pack under `gaara/_packages/{agents,skills,profiles}`, so a plain wheel install already
has the `builtin/*` components and the shipped profile.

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
- **Experimental / local.** Not published to PyPI; no marketplace or backend.
- The wheel ships the starter pack; `GAARA_PACKAGES_HOME` overrides the pack root
  (custom/dev pack).

## See also

- [`docs/ROADMAP.md`](ROADMAP.md) — Fase 7 (qualidade e release MVP).
- [`docs/PROJECT_SPEC.md`](PROJECT_SPEC.md) — §6 critério 24 (coverage in CI).
