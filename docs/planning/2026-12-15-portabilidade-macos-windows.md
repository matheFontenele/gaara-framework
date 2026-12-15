# Portabilidade: macOS + Windows

> Design + plano para o GAARA rodar em macOS e Windows, além do Linux.

## Intent / why

Hoje o GAARA é oficialmente Linux-only, mas o bloqueio real é pequeno: dois pontos
POSIX em `fsutil.py` (`import fcntl` / `fcntl.flock` e `os.O_DIRECTORY` no `fsync_dir`) e
defaults de path XDG. Todo o resto (`os.replace`, `Path`, checks de symlink, painel TSX)
é portável, e os testes já isolam via `GAARA_*_HOME`. Tornar multiplataforma é,
portanto, cirúrgico: abstrair o lock, ajustar paths do Windows e provar na CI (matriz).

## Goals

- `import gaara` e o CLI funcionam em **Windows** (hoje quebram no import por `fcntl`).
- macOS funciona (já funciona por ser POSIX) e passa a ser **suportado/testado**.
- Lock de arquivo e escrita atômica funcionam nos 3 SO, **sem dependência nova** (stdlib).
- Suíte verde em **ubuntu + macos + windows** numa matriz de CI.
- docs/classifiers/RELEASE refletem Linux + macOS + Windows.

## Non-goals

- Sem redesenho de UX, sem novos backends de host além do OpenCode.
- Sem mudar paths de Linux/macOS existentes (sem migração forçada para usuários atuais).
- Sem suporte a outros hosts nem a ambientes sem `Path`/stdlib.

## Constraints

- Python 3.12+, stdlib apenas. OpenCode como host.
- Linux/macOS mantêm XDG (`~/.config`, `~/.local/share`); Windows usa defaults nativos.
- Qualquer `GAARA_*_HOME` continua sendo override (inclusive nos testes).
- Não regride: 377+ testes verdes no Linux, ruff limpo, node 27/27.

## Decisions (aprovadas)

- **D1 Lock** — stdlib: `fcntl.flock` em POSIX, `msvcrt.locking` em Windows. Sem `portalocker`.
- **D2 Paths Windows** — `%APPDATA%\gaara` (config) e `%LOCALAPPDATA%\gaara\{data,state}`; override por env.
- **D3 macOS paths** — manter XDG (sem mudança).
- **D4 Host OpenCode** — `~/.config/opencode` em todos os SO; `GAARA_OPENCODE_CONFIG_HOME` override.
- **D5 `fsync_dir`** — no-op no Windows (`O_DIRECTORY`/open-dir não existem lá).
- **D6 Escopo "funciona"** — suíte verde na matriz de CI + docs; sem redesenho.
- **D7 Compat** — Linux/macOS não mudam de path; Windows usa defaults nativos.

## Mudanças por arquivo

- `src/gaara/fsutil.py` — abstração de lock (`_try_lock`/`_unlock` por SO), `import fcntl`
  só em POSIX, `import msvcrt` só em Windows; `fsync_dir` no-op em Windows; manter
  `atomic_write_*` (já portável: `os.open`/`os.replace`).
- `src/gaara/paths.py` — `Paths.resolve()` ramifica em `os.name == "nt"` para os defaults
  nativos, mantendo `GAARA_*_HOME` e o XDG no POSIX. `opencode_config_dir()` mantém
  `~/.config/opencode` + override.
- `tests/unit/test_fsutil.py` (novo) — lock adquire/libera, timeout sob contenção,
  `atomic_write_text` round-trip, `fsync_dir` não explode (portável).
- `tests/unit/test_paths.py` (novo) — defaults por SO (monkeypatch `os.name`), env override
  vence, macOS/Linux = XDG.
- `.github/workflows/ci.yml` — matriz `os: [ubuntu-24.04, macos-latest, windows-latest]`
  nos jobs `test` e `package` (ou ao menos `test`); cobrir a queda específica de SO.
- `pyproject.toml` — classifiers de SO (Linux + macOS + Windows).
- `README.md`, `docs/RELEASE.md`, `docs/USAGE.md`, `docs/SPEC.md` — "Linux-only" → Linux/macOS/Windows.
- `docs/MANUAL_TESTS.md` — nota de que o runtime de host é validado por SO (OpenCode).

## Riscos / têm que ser tratados

- **Symlink em Windows**: criar symlink pode exigir privilégio no runner. Testes que
  *criam* symlink para validar rejeição podem precisar de `skipif(os.name == "nt")` ou
  `pytest.mark.skipif` quando `os.symlink` falha. Detectar na 1ª rodada da CI Windows.
- **Configuração do lock no Windows**: `msvcrt.locking` sinaliza contenção como `OSError`
  (não `BlockingIOError`); o `_try_lock` trata ambos por SO.
- **Separadores de path / `/tmp`**: alguns testes podem assumir `/tmp`; ajustar p/ `tmp_path`.
- **`os.chmod`**: no Windows é quase no-op; `atomic_write` mantém a chamada (sem efeito ruim).
- **CI Windows pode revelar mais**: a matriz é o teste de aceite; iterar até verde.

## Lotes

1. **Núcleo portável**: `fsutil.py` + `paths.py` + testes unitários. (Prova local no Linux.)
2. **CI + docs**: matriz de SO, classifiers, README/RELEASE/USAGE/SPEC. Rodar a matriz na
   branch e corrigir a queda específica de SO (ex.: skip de symlink no Windows).
3. **Fechamento**: merge em `main` (ci verde nos 3 SO), sinalizar no release notes.

## O que fica com o builder

- A forma exata do `_try_lock`/`_unlock` por SO (assinaturas e tratamento de erro).
- Se `package` também entra na matriz ou só `test` (custo × cobertura).
- A redação exata dos docs por SO e o ajuste dos testes que criam symlink.
