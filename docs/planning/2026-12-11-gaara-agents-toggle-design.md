# GAARA agents toggle — design (2026-12-11)

## Intent

Ligar/desligar agentes pelo painel do OpenCode: `/gaara_agents` lista **todos** os
agentes do GAARA (habilitados e desabilitados) com o estado atual e permite
**enable/disable** com efeito **imediato no OpenCode**.

## Escopo

1. **CLI**
   - `gaara list --json` — saída legível por máquina (`[{id, kind, enabled, audit, ...}]`),
     sem tabela. É como o painel vê os desabilitados (o host só tem os instalados).
   - `gaara agent enable <id> --apply` — habilita (audita) e, com `--apply`, materializa.
   - `gaara agent disable <id> --apply` — desabilita e, com `--apply`, **remove aquele
     agente do host** (`opencode.uninstall(paths, [id])`).
   - Idempotentes; `--apply` opcional.
2. **Painel** (`agents.mjs` + `tui.tsx`)
   - Helper puro `agentRows(jsonText)` → `[{id, enabled}]` (tolerante a JSON inválido → `[]`).
   - Novo comando `gaara.agents` (slash `gaara_agents`): roda `gaara list --json`, mostra um
     `dialog.select` com `shortName` + estado (`on`/`off`), confirma, roda
     `gaara agent enable|disable <id> --apply --yes`, toast + refresh.
   - `/gaara_manager` e `/gaara_manage` (ctrl+g) ficam inalterados.
3. **Docs**: README (tabela slash) + USAGE.

## Decisões (aprovadas no chat)

- Onde: novo `/gaara_agents` (lista + toggle).
- Ao desabilitar: **remove do OpenCode na hora** (`--apply` → uninstall do componente).

## Dados / API

- Estado `enabled` vive no registro do GAARA (`registry`), é o que `list`/`_desired_state` usam.
- `gaara list --json` → JSON puro no stdout; o painel faz `JSON.parse`.
- Remoção por componente: `opencode.uninstall(paths, component_ids)` já suporta lista de ids.

## Componentes e arquivos

1. `src/gaara/cli/__init__.py`
   - `list`: nova flag `--json`; com ela, imprime `json.dumps` dos componentes e retorna (sem tabela).
   - `agent enable`: nova flag `--apply` → `_apply_to_host` ao final.
   - `agent disable`: nova flag `--apply` → `opencode.uninstall(paths, [component_id])` sob `host.lock`.
2. `src/gaara/plugin/opencode/agents.mjs`
   - `agentRows(jsonText)` (puro; testado com `node:test`).
3. `src/gaara/plugin/opencode/tui.tsx`
   - comando `gaara.agents` (`slash: gaara_agents`): `runGaara(["list","--json"])` →
     `agentRows` → `dialog.select` agente → `dialog.confirm` → spawn
     `agent enable|disable <id> --apply --yes` → toast + refresh.
4. Docs: `docs/USAGE.md`, `README.md`.
5. Testes:
   - CLI: `list --json` é JSON parseável; `enable --apply` materializa; `disable --apply`
     remove o arquivo do host; idempotência de enable/disable.
   - node: `agentRows`.
   - suíte existente verde + `ruff`.

## Não-objetivos

- Importar agente de pasta / criar agente do zero pelo painel.
- `agent remove` (apagar do GAARA) pelo painel.
- Apagar a pasta-fonte de qualquer agente.

## Riscos

- `agent enable` em política estrita pode exigir aprovação; o painel usa `--yes`
  (mesmo comportamento do add de skill no painel) — aprova automaticamente.
- Sem `--apply`, nada muda no host (por design).
- Render dos diálogos só verificável na TUI real.
