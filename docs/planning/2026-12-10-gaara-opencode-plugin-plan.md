# GAARA OpenCode Plugin (painel) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um plugin próprio do GAARA que mostra, na sidebar do OpenCode, os agentes `gaara-*` com seus modelos (e o profile GAARA ativo) — sem os agentes do OMO.

**Architecture:** Um plugin ESM de arquivo único (`gaara.opencode-plugin.js`) que lê os `.md` de agente do GAARA no disco (frontmatter, identificados pelo marcador `# gaara:managed`) e registra um slot `sidebar_content`. O GAARA (Python) ganha um comando **opt-in** `gaara plugin install|uninstall` que copia o arquivo para um diretório gerenciado e registra o `file://` na config do host (idempotente, com backup). O `gaara install` normal **não** é tocado.

**Tech Stack:** Node ESM (sem build; `@opentui/solid` + `solid-js` são providos pelo host), `node:test` (stdlib) para testes JS; Python 3.12 + Typer + pytest para o instalador.

**Spec:** `docs/planning/2026-12-10-gaara-opencode-plugin-design.md`

## Global Constraints

- Host: OpenCode **v2.2.0**; `ORCA_OPENCODE_PLUGIN_API=v2`. Plugin id: **`gaara-panel`**.
- Config do host: `~/.config/opencode` (via `gaara.paths.opencode_config_dir()`); nunca hardcodar.
- Marcador de agente GAARA no frontmatter: linha iniciando com **`# gaara:managed `** (primeira linha dentro do `---`).
- Profile ativo: texto plano em `<state>/active_profile` (`gaara.profiles.active_profile_path`, fallback `default`).
- Plugin só **lê** estado do host; nunca escreve. Falha segura: sem slot → não registra nada, só loga.
- `gaara install` normal NÃO edita config do host (fronteira existente, `adapters/opencode/__init__.py:9`). Só o comando dedicado toca, com backup + idempotência.
- Zero dependências novas no Python; zero dependências de runtime no Node além do que o host injeta.
- Rode tudo via `.venv/bin/…` (ex.: `.venv/bin/gaara`, `.venv/bin/python -m pytest -o addopts="" -q`).

## Review Focus

- **Host v1 vs v2:** em host que não expõe o slot (v1 sem `tui`), o plugin não pode derrubar a TUI — deve no-op silencioso. (Task 3)
- **Config do host ausente/malformada:** `tui.json` inexistente ou não-JSON → `install` deve criar/errar limpo, nunca corromper nem perder chaves existentes. (Task 4)
- **Idempotência:** rodar `gaara plugin install` duas vezes não duplica a entrada; `uninstall` remove só a entrada do GAARA, preservando plugins de terceiros (ex.: `orca-…`). (Task 4)
- **Filtro correto:** só `gaara-*` com marcador `# gaara:managed` aparecem; agentes não-GAARA (ex.: `orchestrator` do OMO) nunca entram. (Task 2)
- **Frontmatter hostil:** `.md` sem `model:` ou com `---` incompleto não pode quebrar a lista (item sem modelo, sem exceção). (Task 2)

---

### Task 1: Spike — fixar a API de slot e o arquivo de registro (descartável)

**Files:**
- Create (temporário, descartado ao fim): `/tmp/opencode/gaara-spike/*.js`
- Create: `docs/planning/2026-12-10-gaara-plugin-spike.md`

**Interfaces:**
- Produces: as **decisões fixadas** que as Tasks 3–4 usam — (a) arquivo que registra o plugin TUI (`tui.json` vs `opencode.json`), (b) a forma-chave/valor, (c) a chamada de registro do slot no v2, (d) os primitivos de componente que renderizam texto.

- [ ] **Step 1: Escrever plugin mínimo** em `/tmp/opencode/gaara-spike/gaara.opencode-plugin.js`

```js
export default {
  id: "gaara-panel",
  setup(ctx) {
    const d = ctx?.ui?.slot?.({ append: "sidebar.content", render: () => null });
    return typeof d === "function" ? d : undefined;
  },
  async tui(api) {
    if (!api?.slots?.register) return;
    api.slots.register({ slots: { sidebar_content: () => null } });
  },
};
```

- [ ] **Step 2: Testar registro via `tui.json`**

Ler `~/.config/opencode/tui.json`, adicionar `"file:///tmp/opencode/gaara-spike/gaara.opencode-plugin.js"` ao array `plugin` (backup antes). Abrir `opencode` num diretório qualquer e conferir (ou `opencode debug …`) se o plugin carrega e o slot aparece.

Resultado esperado: registrar e anotar se carregou. Se não, reverter o `tui.json` e ir ao Step 3.

- [ ] **Step 3: Testar registro via `opencode.json`**

Repetir com `~/.config/opencode/opencode.json` → `plugin: [...]`. Anotar qual arquivo o host realmente lê.

- [ ] **Step 4: Fixar a renderização**

Trocar o `null` por um nó de texto mínimo (ex.: `createElement("text", null, "GAARA")` de `@opentui/solid`, conforme o host expõe). Anotar o import e o nome do primitivo (`box`/`text`/`h`) que renderiza.

- [ ] **Step 5: Registrar achados** em `docs/planning/2026-12-10-gaara-plugin-spike.md`

Conteúdo: arquivo de registro escolhido, trecho exato de registro do slot, import/primitivo de render, versão do host, e o que **não** funcionou.

- [ ] **Step 6: Limpar** — reverter `tui.json`/`opencode.json` aos backups e remover `/tmp/opencode/gaara-spike`. Sem commit de código do spike (só o doc de achados).

- [ ] **Step 7: Commit**

```bash
git add docs/planning/2026-12-10-gaara-plugin-spike.md
git commit -m "docs: spike findings for gaara opencode panel plugin"
```

---

### Task 2: Leitor puro de agentes GAARA (Node)

**Files:**
- Create: `src/gaara/plugin/opencode/agents.mjs`
- Test: `src/gaara/plugin/opencode/agents.test.mjs`

**Interfaces:**
- Consumes: nada.
- Produces: `export function readGaaraAgents(agentsDir: string): Array<{ id: string, mode: string, model: string, description: string }>` — só arquivos `gaara-*.md` cujo frontmatter contém a linha `# gaara:managed `; `id` = nome do arquivo sem `.md`; campos ausentes viram `""`. Ordena por `id`.

- [ ] **Step 1: Escrever o teste que falha**

```js
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { readGaaraAgents } from "./agents.mjs";

function write(dir, name, body) { writeFileSync(join(dir, name), body); }

test("lê só gaara-* com marcador e extrai mode/model", () => {
  const d = mkdtempSync(join(tmpdir(), "gaara-"));
  write(d, "gaara-orchestrator.md",
    "---\n# gaara:managed component=builtin/orchestrator source=sha256:x\n" +
    "description: \"Plans.\"\nmode: primary\nmodel: 9router/Alucom\npermissions:\n  - x\n---\nbody\n");
  write(d, "orchestrator.md", "---\nmodel: 9router/Alucom\n---\n"); // não-GAARA
  const got = readGaaraAgents(d);
  assert.deepEqual(got, [{ id: "gaara-orchestrator", mode: "primary", model: "9router/Alucom", description: "Plans." }]);
});

test("agente sem model não quebra (model vazio)", () => {
  const d = mkdtempSync(join(tmpdir(), "gaara-"));
  write(d, "gaara-x.md", "---\n# gaara:managed component=local/x source=sha256:y\nmode: subagent\n---\n");
  assert.deepEqual(readGaaraAgents(d), [{ id: "gaara-x", mode: "subagent", model: "", description: "" }]);
});

test("diretório inexistente → lista vazia", () => {
  assert.deepEqual(readGaaraAgents("/no/such/dir"), []);
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: FAIL (módulo não existe).

- [ ] **Step 3: Implementar `agents.mjs`**

Ler o diretório com `node:fs`; para cada `gaara-*.md`, pegar o bloco entre o primeiro par de linhas `---`, exigir uma linha que comece com `# gaara:managed `, e extrair `mode:`, `model:`, `description:` por regex `^\s*<key>:\s*(.*)$` (remover aspas `"` das pontas do valor). `description` JSON-quoted: `JSON.parse` do valor quando começar com `"`, senão texto cru.

- [ ] **Step 4: Rodar e ver passar**

Run: `node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: PASS (3 testes).

- [ ] **Step 5: Commit**

```bash
git add src/gaara/plugin/opencode/agents.mjs src/gaara/plugin/opencode/agents.test.mjs
git commit -m "feat(plugin): pure gaara agent reader for opencode panel"
```

---

### Task 3: Plugin de sidebar

**Files:**
- Create: `src/gaara/plugin/opencode/gaara.opencode-plugin.js`
- Test: manual (host) — o comportamento de UI não é unit-testável aqui; use o spike (Task 1) como referência.

**Interfaces:**
- Consumes: `readGaaraAgents(dir)` (Task 2); a decisão de registro/render do **Task 1**.
- Produces: default export `{ id: "gaara-panel", setup(ctx), tui(api) }` que registra o slot `sidebar_content` e desenha `GAARA · <profile>` + uma linha por agente (`id` + `model`).

- [ ] **Step 1: Implementar o entry**

Usar exatamente o arquivo de registro + a chamada de slot + o primitivo de render fixados na Task 1. Resolver o diretório de agentes por `process.env.OPENCODE_CONFIG_DIR || join(os.homedir(), ".config", "opencode")` + `/agents`. Ler o profile ativo de `join(process.env.XDG_STATE_HOME || join(os.homedir(), ".local", "state"), "gaara", "active_profile")` (fallback `"default"`). Render: título + `readGaaraAgents(agentsDir)` mapeado para linhas `name  model`. Sem agentes → linha única "GAARA · nenhum agente". Re-ler em cada render (barato) para refletir mudanças pós-`gaara install`.

- [ ] **Step 2: Verificar no host (manual)**

Registrar o arquivo como no spike, abrir `opencode`, confirmar: aparece o painel GAARA com os 5 agentes e seus modelos; os agentes do OMO **não** aparecem nele.

- [ ] **Step 3: Commit**

```bash
git add src/gaara/plugin/opencode/gaara.opencode-plugin.js
git commit -m "feat(plugin): gaara sidebar panel entry"
```

---

### Task 4: Instalador Python do plugin (install/uninstall)

**Files:**
- Create: `src/gaara/hostplugin.py`
- Test: `tests/unit/test_hostplugin.py`

**Interfaces:**
- Consumes: `gaara.paths.Paths` (`config`, `state`), a decisão de arquivo/key do Task 1.
- Produces:
  - `PLUGIN_FILENAME = "gaara.opencode-plugin.js"`
  - `plugin_source() -> Path` (o arquivo empacotado, `src/gaara/plugin/opencode/gaara.opencode-plugin.js`)
  - `managed_plugin_path(paths) -> Path` (`paths.config / "host" / "opencode" / "plugins" / PLUGIN_FILENAME`)
  - `install(paths, *, config_dir: Path) -> list[str]` — copia o arquivo e garante o `file://<managed>` (Task 1 define key/arquivo) na config indicada; cria backup `<file>.gaara-bak`; idempotente. Retorna as ops.
  - `uninstall(paths, *, config_dir: Path) -> list[str]` — remove a entrada exata (preservando outras) e o arquivo gerenciado.

- [ ] **Step 1: Teste que falha — install cria arquivo + entrada, uma vez só**

```python
def test_plugin_install_idempotent(tmp_path):
    from gaara import hostplugin, paths as paths_mod

    p = paths_mod.Paths(config=tmp_path / "cfg", data=tmp_path / "data", state=tmp_path / "state")
    p.ensure()
    cfg = tmp_path / "opencode"
    cfg.mkdir()
    (cfg / "tui.json").write_text('{\n  "plugin": ["file:///x/orca.js"]\n}\n')
    assert hostplugin.install(p, config_dir=cfg) != []
    assert (p.config / "host/opencode/plugins" / hostplugin.PLUGIN_FILENAME).is_file()
    hostplugin.install(p, config_dir=cfg)  # 2ª vez
    import json

    data = json.loads((cfg / "tui.json").read_text())
    url = "file://" + str(p.config / "host/opencode/plugins" / hostplugin.PLUGIN_FILENAME)
    assert data["plugin"].count(url) == 1
    assert "file:///x/orca.js" in data["plugin"]  # terceiro preservado
    assert (cfg / "tui.json.gaara-bak").is_file()


def test_plugin_uninstall_removes_only_gaara(tmp_path):
    from gaara import hostplugin, paths as paths_mod
    import json

    p = paths_mod.Paths(config=tmp_path / "cfg", data=tmp_path / "data", state=tmp_path / "state")
    p.ensure()
    cfg = tmp_path / "opencode"
    cfg.mkdir()
    (cfg / "tui.json").write_text('{"plugin": ["file:///x/orca.js"]}')
    hostplugin.install(p, config_dir=cfg)
    hostplugin.uninstall(p, config_dir=cfg)
    data = json.loads((cfg / "tui.json").read_text())
    assert data["plugin"] == ["file:///x/orca.js"]
    assert not (p.config / "host/opencode/plugins" / hostplugin.PLUGIN_FILENAME).exists()
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -o addopts="" -q tests/unit/test_hostplugin.py`
Expected: FAIL (módulo/funções inexistentes).

- [ ] **Step 3: Implementar `src/gaara/hostplugin.py`**

Usar `json` (stdlib) + `gaara.fsutil.atomic_write_text`. Ler a config alvo; se não existir, começar `{}`. Garantir a lista no key fixado (Task 1; assuma `"plugin"` em `tui.json` e ajuste conforme o spike). `install` grava backup na 1ª vez. `uninstall` remove só o `file://<managed>` exato e o arquivo. Tolerar arquivo de config inválido levantando erro claro (`RuntimeError`) sem sobrescrever.

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest -o addopts="" -q tests/unit/test_hostplugin.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/gaara/hostplugin.py tests/unit/test_hostplugin.py
git commit -m "feat: host plugin installer (marker-safe, idempotent)"
```

---

### Task 5: CLI `gaara plugin install|uninstall`

**Files:**
- Modify: `src/gaara/cli/__init__.py` (novo sub-app `plugin`)
- Test: `tests/integration/test_plugin_cli.py`

**Interfaces:**
- Consumes: `gaara.hostplugin.install/uninstall`, `gaara.paths.opencode_config_dir()`.
- Produces: `gaara plugin install [--host opencode] [--dry-run]` e `gaara plugin uninstall [--host opencode]`; códigos de saída 0/1 consistentes com os demais comandos.

- [ ] **Step 1: Teste que falha (CliRunner)**

```python
def test_plugin_cli_install_then_uninstall(tmp_path, monkeypatch):
    monkeypatch.setenv("GAARA_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("GAARA_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("GAARA_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GAARA_OPENCODE_CONFIG_HOME", str(tmp_path / "opencode"))
    from typer.testing import CliRunner
    from gaara.cli import app

    r = CliRunner().invoke(app, ["plugin", "install", "--host", "opencode"])
    assert r.exit_code == 0
    r = CliRunner().invoke(app, ["plugin", "uninstall", "--host", "opencode"])
    assert r.exit_code == 0
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -o addopts="" -q tests/integration/test_plugin_cli.py`
Expected: FAIL (`No such command 'plugin'`).

- [ ] **Step 3: Implementar o sub-app `plugin`**

`typer.Typer()` com `install`/`uninstall`; `--host` default `opencode` (único suportado por ora → erro claro se outro); `--dry-run` no install. `install` chama `hostplugin.install(paths, config_dir=paths.opencode_config_dir_for_host)` e imprime as ops. Reutilizar helpers de output/exit do arquivo.

- [ ] **Step 4: Rodar e ver passar + suíte completa**

Run: `.venv/bin/python -m pytest -o addopts="" -q`
Expected: PASS (baseline atual + novos).

- [ ] **Step 5: Commit**

```bash
git add src/gaara/cli/__init__.py tests/integration/test_plugin_cli.py
git commit -m "feat(cli): gaara plugin install|uninstall"
```

---

### Task 6: Empacotamento, docs e aceitação

**Files:**
- Modify: `pyproject.toml` (garantir que `src/gaara/plugin/opencode/*.js` entra no wheel)
- Modify: `docs/USAGE.md` (seção "Painel no OpenCode")
- Modify: `docs/ACCEPTANCE.md` + `tests/acceptance/test_acceptance_map.py` (1 critério → 1 teste)

**Interfaces:**
- Consumes: tudo acima.
- Produces: um critério de aceitação "o comando `gaara plugin install` é idempotente e reversível", ligado a um teste nomeado.

- [ ] **Step 1: Confirmar empacotamento do `.js`**

Buildar e inspecionar: `python -m build` então `python -c "import zipfile,glob; z=zipfile.ZipFile(glob.glob('dist/*.whl')[-1]); print([n for n in z.namelist() if n.endswith('.opencode-plugin.js')])"`.
Expected: o caminho aparece. Se não, adicionar `[tool.hatch.build.targets.wheel] ... force-include` para `src/gaara/plugin/opencode`.

- [ ] **Step 2: Documentar** o comando + o efeito (registra em `tui.json`; remover com `uninstall`; não afeta `install`).

- [ ] **Step 3: Critério de aceitação + teste** (linha em `ACCEPTANCE.md`, função test com nome congelado no mapa).

- [ ] **Step 4: Verificação final**

Run: `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/python -m pytest -o addopts="" -q && node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: tudo verde.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "docs+packaging: gaara opencode panel plugin"
```

---

## Revision after Task 1 spike (supersedes parts of Tasks 2–5)

Ver `docs/planning/2026-12-10-gaara-plugin-spike.md`. Mudanças:
- **Dados:** usar `context.data.location.agent.list(loc)` (+ `model.list`) filtrados por `id.startsWith("gaara-")`; **não** parsear `.md`. A Task 2 vira módulo puro de filtro/format que recebe a lista de agentes (sem fs).
- **Arquivo do plugin:** `tui.tsx` (o host transpila TSX em runtime), não `.js`.
- **Registro:** `cli.json` → `plugins` (TUI-only), entrada `file://<dir>`. `opencode.json`/`tui.json` não.
- **Verificação headless:** smoke via `OPENCODE_CLI_CONFIG_CONTENT` + `opencode --standalone` em pty, com dump gated por env (sem tocar config do usuário).

## Self-Review

- **Cobertura do spec:** painel (Tasks 2–3), entrega opt-in idempotente (Tasks 4–5), fonte de dados = `.md` do GAARA (Task 2), falha segura/anti-edição silenciosa (Tasks 3–4 constraints), empacotamento/docs (Task 6). Spikes/risco de API (Task 1). ✅
- **Tipos consistentes:** `readGaaraAgents` (Task 2) usado na Task 3; `install/uninstall` (Task 4) usados na Task 5; `PLUGIN_FILENAME`/`managed_plugin_path` só no Task 4. ✅
- **Review Focus → testes:** filtro/frontmatter hostil (Task 2), idempotência/preservar terceiros/config ausente-malformada (Task 4), extensão real feita na Task 6. Host v1 no-op = verificação manual na Task 3 (não unit-testável). ✅
- **Proporção:** o plano é guia; corpos de código longos ficam ao implementador. ✅
