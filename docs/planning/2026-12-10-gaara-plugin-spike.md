# Spike — Plugin TUI do GAARA no OpenCode V2 — achados (2026-12-10)

Executado no host real **OpenCode v2.2.0** (`channel=latest`), sem editar arquivos do usuário:
config injetada via `OPENCODE_CLI_CONFIG_CONTENT='{"plugins":["file:///tmp/opencode/gaara-spike"]}'`
e `opencode --standalone` em pty. Plugin descartável em `/tmp/opencode/gaara-spike`.

## O que funcionou

- **Forma do plugin (V2):**
  ```tsx
  import { Plugin } from "@opencode/plugin/tui";
  export default Plugin.define({ id: "gaara-panel", async setup(context) { ... } });
  ```
  Carregou (`plugin reconciliation ... plugins=18`, sem erro). `context.app.version = "2.2.0"`.
- **Slot:** `context.ui.slot({ append: "sidebar.content", render: () => <text>…</text> })`
  registrou e retornou função de dispose. JSX compila/roda em runtime (`.tsx` local, sem build).
- **Dados do host (melhor que parsear `.md`):**
  - `const loc = context.location ?? context.data.location.default()`
  - `await context.data.location.agent.sync(loc)` → `context.data.location.agent.list(loc)`
    → 12 agentes. Forma por agente: `{ id, name, mode, model?: { providerID, id }, description?, hidden, permissions, request, system }`.
  - `await context.data.location.model.sync(loc)` → `model.list(loc)` → 490 modelos
    (`{ id, modelID, providerID, name, ... }`).
  - `provider.list(loc)` → providers.
- **Agentes GAARA observados** (filtrando `id.startsWith("gaara-")`):
  `gaara-orchestrator` (primary, 9router/Alucom), `gaara-explorer` (subagent, 9router/lite-models),
  `gaara-implementer`/`gaara-security`/`gaara-tester` (subagent, 9router/Alucom).

## Decisões fixadas (substituem suposições do plano)

- **TSX**, não JS puro: o host transpila `tui.tsx` em runtime. Local dir sem `package.json` =
  arquivo `tui.tsx` na raiz.
- **Registro:** `cli.json` → `plugins` (TUI-only), entrada `file://<dir-do-plugin>`.
  Config recarrega sozinha (sem restart); `OPENCODE_CLI_CONFIG_CONTENT` serve para smoke sem editar.
- **Fonte de dados = host API** (`data.location.agent.list` + `model.list`), **não** parsing de `.md`.
- **Modelo exibido** = `providerID/id` (ex.: `9router/Alucom`); nome amigável via `model.list` é opcional.
- **Filtro** = `id.startsWith("gaara-")` (cobre o fallback `gaara-local-<slug>`).

## Não verificado (fica para o humano ver)

- Aparência do texto no `sidebar.content` (só dá para ver na TUI). Sem erro de registro/JSX é a
  evidência headless possível.