# Portabilidade macOS + Windows — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fazer o GAARA importar e rodar em Windows e macOS (além de Linux), com lock/paths portáveis e CI verde numa matriz de 3 SO.

**Architecture:** Abstrai o único bloqueio POSIX (`fcntl`/`O_DIRECTORY`) atrás de helpers por SO em `fsutil.py`, e ramifica os defaults de path em `paths.py` para o Windows (`APPDATA`/`LOCALAPPDATA`), mantendo XDG e os overrides `GAARA_*_HOME`. A prova é a matriz de CI.

**Tech Stack:** Python 3.12 (stdlib: `fcntl`/`msvcrt`), pytest, GitHub Actions.

**Spec:** `docs/planning/2026-12-15-portabilidade-macos-windows.md`

## Global Constraints

- stdlib apenas (sem `portalocker`). `fcntl` só em POSIX, `msvcrt` só em Windows.
- Linux/macOS mantêm XDG; Windows usa `%APPDATA%`/`%LOCALAPPDATA%`. `GAARA_*_HOME` sempre vence.
- Não regride: suíte verde no Linux, ruff limpo, node 27/27.
- Gate roda **como o CI**: `pytest` (bare).

## Review Focus

- **Lock no Windows com contenção** → `msvcrt.locking` levanta `OSError`, não `BlockingIOError`; o retry precisa tratar por SO (senão trava ou explode). Pinado por teste de timeout sob contenção.
- **`fsync_dir` no Windows** → `os.O_DIRECTORY`/open-dir não existem; precisa virar no-op (senão `AttributeError`/`OSError`). Pinado por teste que chama `fsync_dir` numa tmp dir.
- **Paths por SO** → defaults errados apontariam o estado para lugar inesperado; pinado por teste com `monkeypatch` de `os.name`.
- **Symlink em Windows** → testes que criam symlink podem exigir privilégio; isolar com skip quando `os.symlink` falhar.
- **`os.replace`/atômico** → já portável; confirmar round-trip.

---

### Task 1: `fsutil.py` portável (lock + fsync_dir) + testes

**Files:**
- Modify: `src/gaara/fsutil.py`
- Create: `tests/unit/test_fsutil.py`

**Interfaces:**
- Produces: `file_lock(lock_path, *, timeout)` mantém a assinatura; `fsync_dir(path)` vira no-op em Windows; `atomic_write_bytes/text` inalterados.

- [ ] **Step 1: Escrever `tests/unit/test_fsutil.py` (falha primeiro)**

Testes mínimos:
```python
import os, threading, time, pytest
from gaara import fsutil

def test_atomic_write_round_trip(tmp_path):
    p = tmp_path / "a.txt"; fsutil.atomic_write_text(p, "oi")
    assert p.read_text() == "oi"

def test_fsync_dir_does_not_raise(tmp_path):
    fsutil.fsync_dir(tmp_path)  # no-op no Windows, fsync no POSIX

def test_lock_exclusive_timeout(tmp_path):
    lock = tmp_path / "l.lock"; got = {}
    with fsutil.file_lock(lock, timeout=0.2):
        with pytest.raises(fsutil.LockTimeoutError):
            with fsutil.file_lock(lock, timeout=0.2): pass

def test_lock_released_then_reacquired(tmp_path):
    lock = tmp_path / "l.lock"
    with fsutil.file_lock(lock): pass
    with fsutil.file_lock(lock, timeout=1): pass
```
- [ ] **Step 2: Rodar e ver falhar no import (Windows) / passar no Linux**

Run: `.venv/bin/pytest -o addopts="" -q tests/unit/test_fsutil.py`
Expected: no Linux passa; a portabilidade é validada na CI (Task 3).

- [ ] **Step 3: Reescrever `fsutil.py`**

- `import os, time, contextlib`, `from pathlib import Path`.
- Em POSIX (`os.name != "nt"`): `import fcntl`; `_try_lock(fd)`→`fcntl.flock(fd, LOCK_EX|LOCK_NB)`, `_unlock(fd)`→`LOCK_UN`.
- Em Windows (`os.name == "nt"`): `import msvcrt`; `_try_lock(handle)`→`handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)`; `_unlock(handle)`→`handle.seek(0); msvcrt.locking(fileno, LK_UNLCK, 1)`.
- `file_lock`: manter loop com deadline; **no Windows** tratar `OSError` (contenção) e no POSIX `BlockingIOError`.
- `fsync_dir`: `if os.name == "nt": return` (sem O_DIRECTORY).
- `atomic_write_bytes`: manter; `os.chmod`/`os.replace` já são portáveis.

- [ ] **Step 4: Rodar testes (verde no Linux) → aguardar CI para Windows/macOS**

Run: `.venv/bin/pytest -o addopts="" -q tests/unit/test_fsutil.py`
Expected: PASS.

- [ ] **Step 5: Commit** — `feat(fsutil): portable advisory lock and fsync (POSIX + Windows)`

---

### Task 2: `paths.py` com defaults de Windows + testes

**Files:**
- Modify: `src/gaara/paths.py`
- Create: `tests/unit/test_paths.py`

**Interfaces:**
- Consumes: nada de Task 1.
- Produces: `Paths.resolve()` inalterado em assinatura; defaults por SO.

- [ ] **Step 1: `tests/unit/test_paths.py` (falha primeiro)**

```python
import os, importlib
import pytest
from gaara import paths

def _resolve_with(monkeypatch, osname, env):
    monkeypatch.setattr(os, "name", osname)
    for k in ("GAARA_CONFIG_HOME","GAARA_DATA_HOME","GAARA_STATE_HOME"): monkeypatch.delenv(k, raising=False)
    for k,v in env.items(): monkeypatch.setenv(k, v)
    importlib.reload(paths); return paths.Paths.resolve()

def test_env_override_wins(monkeypatch, tmp_path):
    p = _resolve_with(monkeypatch, "posix", {"GAARA_CONFIG_HOME": str(tmp_path/"c")})
    assert p.config == tmp_path/"c"

def test_windows_defaults(monkeypatch, tmp_path):
    p = _resolve_with(monkeypatch, "nt", {"APPDATA": str(tmp_path/"Roaming"), "LOCALAPPDATA": str(tmp_path/"Local")})
    assert p.config == tmp_path/"Roaming"/"gaara"
    assert str(p.data).endswith("Local\\gaara\\data") or str(p.data).endswith("Local/gaara/data")

def test_posix_xdg_defaults(monkeypatch, tmp_path):
    p = _resolve_with(monkeypatch, "posix", {"XDG_CONFIG_HOME": str(tmp_path/"xdg")})
    assert p.config == tmp_path/"xdg"/"gaara"
```
(Reload de módulo é aceitável aqui; alternativa: expor `resolve(os_name=None)` — decidir no build.)

- [ ] **Step 2: Rodar e ver falhar** (Windows default ainda é XDG).
- [ ] **Step 3: `paths.py`** — em `Paths.resolve()`: `if os.name == "nt":` base config = `APPDATA` (fallback `~/AppData/Roaming`), data/state = `LOCALAPPDATA` (fallback `~/AppData/Local`); cada um com `GAARA_*_HOME` vencendo. Senão, lógica XDG atual. `opencode_config_dir()` mantém `~/.config/opencode` + `GAARA_OPENCODE_CONFIG_HOME`.
- [ ] **Step 4: Rodar testes (verde no Linux)** — Run: `.venv/bin/pytest -o addopts="" -q tests/unit/test_paths.py`
- [ ] **Step 5: Commit** — `feat(paths): native Windows defaults (APPDATA/LOCALAPPDATA), XDG kept`

---

### Task 3: Matriz de CI (3 SO) + docs/classifiers, e iteração até verde

**Files:**
- Modify: `.github/workflows/ci.yml`, `pyproject.toml`, `README.md`, `docs/RELEASE.md`, `docs/USAGE.md`, `docs/SPEC.md`, `docs/MANUAL_TESTS.md`

**Interfaces:**
- Consumes: Tasks 1–2.

- [ ] **Step 1: Matriz no `ci.yml`** — job `test` com `strategy.matrix.os: [ubuntu-24.04, macos-latest, windows-latest]` e `runs-on: ${{ matrix.os }}`. Ajustar o passo "Secret absence guard" (shell bash) e o `package` (decidir: matriz só no `test`, ou nos dois). No Windows, `pip install -e ".[dev]"` e `pytest` devem funcionar nativamente.
- [ ] **Step 2: Classifiers + docs** — `pyproject.toml` classifers de SO (Linux, MacOS, Windows) além do `POSIX :: Linux` → ampliar. `README/RELEASE/USAGE/SPEC`: "Linux-only" → "Linux, macOS e Windows".
- [ ] **Step 3: Rodar local (Linux)** — `.venv/bin/pytest -q`, ruff, node 27/27 verdes.
- [ ] **Step 4: Push da branch e observar a matriz** — o CI nos 3 SO é o aceite. Corrigir quedas específicas (tipicamente: teste que cria symlink no Windows → `skipif(os.name=="nt")` ou skip quando `os.symlink` levanta; separadores `/tmp`).
- [ ] **Step 5: Iterar até `test` verde nos 3 SO.**

- [ ] **Step 6: Commit(s)** — um por correção de SO + um final de docs/CI.

---

### Task 4: Fechamento

- [ ] Merge em `main` quando a matriz estiver verde; push.
- [ ] Anotar no `CHANGELOG` (`Unreleased`): "Windows and macOS support (portable lock and paths)".

## Self-Review

- **Spec coverage:** D1→Task1, D2/D3/D4→Task2, D5→Task1, D6/D7→Task3. M4-ish runtime por SO fica em `MANUAL_TESTS`.
- **Step scan:** cada step é acionável e checável; corpos de helper são do builder (assinaturas e comportamento pinados).
- **Type consistency:** `file_lock`/`fsync_dir`/`atomic_write_*` mantêm assinatura; `Paths.resolve()` inalterado.
- **Review Focus:** lock sob contenção, fsync_dir no Windows, paths por SO e symlink têm teste/step dono.
- **Proportion:** plano ≈ design doc; sem transcrição de corpo inteiro.