# GAARA manager — design (2026-12-11)

## Intent

Tornar trivial, pelo painel do OpenCode, **trocar o modelo de um agente** e **gerenciar
suas skills**, sem editar YAML à mão.

## Escopo

- Novo slash **`/gaara_manager`**: escolher **agente** → escolher **Skills** ou **Models**.
  - **Skills** → reaproveita o fluxo atual de add/remove (mesma lógica de `/gaara_manage`
    + `ctrl+g`).
  - **Models** → escolhe o modelo dentre os disponíveis no host, grava o override no
    profile ativo e instala; inclui a opção **reset** (volta ao `agent.yaml.model`).
- Novo comando CLI (não existe hoje):
  - `gaara agent model set <agent> <provider/model> [--profile P] [--project DIR] [--apply]`
  - `gaara agent model reset <agent> [--profile P] [--project DIR] [--apply]`
  - Escreve `models[agent_id] = "provider/model"` (ou remove) no profile global editável
    (`_load_editable_profile` + `profiles.save_global`); `--apply` chama `_apply_to_host`.
- Mantém `ctrl+g` / `/gaara_manage` como atalho **direto de skills** (inalterado).

## Decisões (aprovadas no chat)

- Nome: `gaara_manager` (grafia correta).
- UI de modelos: **2 passos** provider → model.
- `ctrl+g` continua só skills.
- Inclui opção **reset**.

## Dados / API

- Host: `context.data.location.model.sync/list(loc)` → `ModelV2Info[]`
  (`{ id, providerID, name, enabled, status, ... }`).
- Valor do modelo = **`providerID/id`** (mesmo formato de `modelLabel` e do frontmatter
  `model:`). Validado por `MODEL_PATTERN` (`provider/model`).
- Um agente tem **1** modelo (não é lista).

## Componentes e arquivos

1. `src/gaara/cli/__init__.py`
   - sub-app `model` no `agent_app`: `set` e `reset`.
   - valida formato `provider/model` antes de gravar; agente desconhecido → erro.
2. `src/gaara/plugin/opencode/agents.mjs`
   - `groupModelsByProvider(models)` → `[{ providerID, models: [{ id, name, value }] }]`
     (puro; testado com `node:test`).
3. `src/gaara/plugin/opencode/tui.tsx`
   - extrair `manageSkills(agentId)` do `manage` atual; `manage` só escolhe agente e chama.
   - `manager()`: agente → select Skills/Models → Skills=`manageSkills`, Models=`changeModel`.
   - `changeModel(agentId)`: provider select → model select (+ opção reset) → spawn
     `agent model set|reset <agent> <model> --apply`. Toast + refresh.
   - novo comando de keymap `gaara.manager` (slash `gaara_manager`).
4. Docs: `docs/USAGE.md`, `README.md` (tabela de slash commands).
5. Testes:
   - CLI integração: `set` grava `profile.models`; `reset` remove; agente desconhecido
     falha; `--apply` materializa no host; idempotência.
   - node: `groupModelsByProvider`.
   - suíte existente verde + `ruff`.

## Não-objetivos

- Múltiplos modelos por agente.
- Editar `agent.yaml` em disco.
- Add/remove de **agentes** no painel.

## Riscos

- Um provider (ex.: `9router`) pode ter centenas de modelos; o passo 2 fica longo. Mitigação
  inicial: ordenar por nome; se o `dialog.select` do host não filtrar por digitação, avaliar
  filtro depois.
- Render dos diálogos só é verificável na TUI real (carregamento provado headless).
