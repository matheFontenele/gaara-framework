# RELEASE — GAARA Framework (local / experimental MVP)

> Fase 7 of [`docs/ROADMAP.md`](ROADMAP.md). This is an **experimental, local MVP**:
> no PyPI publication, no hosted backend, **Linux-only**. Artifacts are built and
> installed by hand for evaluation.

## Build locally

```bash
python -m build
```

Requires `build` (`pip install build`). Output lands in `dist/`:

- `gaara_framework-0.1.0-py3-none-any.whl` — the **wheel** (runtime only):
  it ships just `src/gaara/**`. The starter pack under `packages/` is **not**
  bundled, so `builtin/*` components are absent from a wheel install.
- `gaara_framework-0.1.0.tar.gz` — the **sdist** (self-contained): it includes
  `src/`, `packages/`, `docs/`, `tests/`, `schemas/`, `pyproject.toml`,
  `README.md`, `CHANGELOG.md`. Installing from the sdist gives you the builtin
  starter pack on disk.

Version is single-sourced from `src/gaara/__init__.py` (`[tool.hatch.version]`).

## Install

```bash
pip install dist/gaara_framework-0.1.0-py3-none-any.whl
# or, to get the builtin pack on disk, install/extract the sdist:
pip install dist/gaara_framework-0.1.0.tar.gz
```

The console entry point is `gaara` (`gaara.cli:main`).

## Enable builtins (opt-in)

Builtin components live under the repo's `packages/` tree and are only visible
when `GAARA_PACKAGES_HOME` points at a real directory (see
`src/gaara/builtin.py`). There is no repo-relative guessing:

```bash
export GAARA_PACKAGES_HOME="<repo>/packages"
```

`builtin/*` discovery is **opt-in** and, for this MVP, is deliberately **not**
bundled into the wheel — set `GAARA_PACKAGES_HOME` to a checkout (or sdist
extract) that contains `packages/`.

## Limitations

- **Linux only.** No macOS/Windows support in the MVP.
- **Experimental / local.** Not published to PyPI; no marketplace or backend.
- Builtin auto-discovery requires `GAARA_PACKAGES_HOME`; the wheel ships runtime
  code only.

## See also

- [`docs/ROADMAP.md`](ROADMAP.md) — Fase 7 (qualidade e release MVP).
- [`docs/PROJECT_SPEC.md`](PROJECT_SPEC.md) — §6 critério 24 (coverage in CI).
