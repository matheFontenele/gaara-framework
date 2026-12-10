# Design — Plugin OpenCode próprio do GAARA (painel) — 2026-12-10

> Escopo escolhido pelo dono: **A) Painel GAARA**. Precedência: este doc > briefing > planos.
> Status: aguardando aprovação do dono (porteira do brainstorming). Nada é implementado antes.

## 1. Intenção e porquê

Hoje o painel/sidebar que o dono usa no OpenCode é **renderizado por um plugin de terceiros**
(`oh-my-opencode-slim`, "OMO"). Ele impõe os agentes dele (`orchestrator, oracle, designer,
fixer, paladin, fast-generic`) e mostra os agentes do GAARA (`gaara-*`) como **Unknown**, porque
só resolve modelo para os nomes internos dele (`ALL_AGENT_NAMES`).

Objetivo: um **plugin próprio do GAARA** que mostre, no mesmo lugar, os **agentes GAARA com seus
modelos**, sem os agentes do OMO — dirigido pelo profile do GAARA (fonte de modelo que o dono já
escolheu).

## 2. Goals / Non-goals / Anti-goals

**Goals**
- Painel (slot de sidebar) listando os agentes `gaara-*` ativos, cada um com **modelo** (e o nome do
  **profile** GAARA ativo no cabeçalho).
- Sem os agentes do OMO no painel do GAARA.
- Sobrevive a restart do OpenCode; `enabled`/`disabled` controlável.
- Instalação e remoção **reversíveis** (uninstall limpo), local-first.

**Non-goals (fica para B/C, later)**
- Presets no estilo OMO, comando `/preset`, troca de modelo pela UI, delegação/orquestração,
  companion, marketplace.

**Anti-goals**
- Editar silenciosamente a config do host (`opencode.json`/`tui.json`) durante `gaara install`.
- Reimplementar o OMO; adicionar runtime Node como dependência do GAARA (Python).
- Anunciar o painel como barreira de segurança (é UI).

## 3. Constraints (levantadas no recon)

- **Frontiera existente:** o adapter OpenCode do GAARA *"nunca edita `opencode.json`, `db` ou
  `repos/` do usuário"* (`src/gaara/adapters/opencode/__init__.py:9`). Registrar um plugin exige
  editar config do host → decisão de entrega abaixo.
- Plugin tem de ser **JS/TS** (runtime do OpenCode). O host injeta `@opentui/solid`, `solid-js`,
  `@opencode-ai/plugin`, `@opencode-ai/sdk` (o OMO importa esses sem declará-los como deps).
- Host atual: **OpenCode v2.2.0**, `ORCA_OPENCODE_PLUGIN_API=v2`. A API de plugin **v2** (usa
  `ctx.ui.slot({append:"sidebar.content", render})`, `ctx.data`, `ctx.app`, `ctx.storage`) difere
  dos tipos do SDK v1 (1.18.32): `api.slots.register({slots:{sidebar_content: render}}`). A forma
  exata precisa ser fixada por **spike**.
- Slots de host conhecidos: `sidebar_title`, `sidebar_content`, `sidebar_footer`, `home_*`,
  `session_prompt`, `app`, `app_bottom`.

## 4. Abordagens consideradas

### 4.1 Como mostrar (o "painel")
- **H1 — Slot de sidebar via plugin.** Registra `sidebar_content` (v1) / `ctx.ui.slot(...)` (v2)
  e renderiza um componente (SolidJS via `@opentui/solid`). **Escolhida**: é exatamente o que o
  OMO faz; dá o mesmo lugar da tela.
- H2 — Só comando (`/gaara`) imprimindo a lista. Não é painel; rejeitada para o MVP.
- H3 — Injetar referências no prompt do orquestrador. Não é visual; rejeitada.

### 4.2 Fonte dos dados (agentes + modelo)
- **D1 — Lista de agentes do host** (`api.client`), filtrando `gaara-*`, pegando `agent.model`.
  **Escolhida**: o modelo já está resolvido no host (o `gaara install` grava `model:` no `.md`),
  então reflete a realidade sem parser de YAML.
- D2 — Ler `~/.config/gaara/profiles/<ativo>.yaml` + store. Precisaria de YAML no Node e casaria
  com o profile "efetivo"; mais peças, mesma informação. Fica para B (skills/profile).

### 4.3 Entrega (instalação)
- **E1 — Comando explícito `gaara plugin install|uninstall`** (opt-in). Escreve o arquivo do
  plugin num diretório gerenciado pelo GAARA e registra em `tui.json` num **bloco com marcador**
  (`# gaara:managed`), com **backup** e remoção idempotente. **Escolhida**: respeita a fronteira
  "install normal não edita config do host"; só o comando dedicado toca, e de forma auditável.
- E2 — Publicar pacote npm; usuário adiciona à mão. Mais atrito/distribuição. Fica para depois.
- E3 — Editar `tui.json` durante `gaara install`. Fere a fronteira documentada. Rejeitada.

## 5. Design (as decisões que são minhas)

- **Artefato:** 1 arquivo ESM `gaara.opencode-plugin.js` (id `gaara-panel`), sem build step, sob
  `~/.config/gaara/host/opencode/plugins/` (dir gerenciado pelo GAARA).
- **Registro:** `tui.json` (e, se necessário, `opencode.json` → `plugin`) apontando
  `file://…/gaara.opencode-plugin.js`; bloco marcado, backup antes de escrever, remoção no uninstall.
- **Conteúdo do painel:** cabeçalho = profile GAARA ativo; linhas = `gaara-*` (nome + modelo);
  atualiza a cada mudança de agents/config. Sem campos de outros plugins.
- **Dados:** lista de agentes via `api.client`, filtro `id.startsWith("gaara-")`.
- **Escrita/estado:** nenhum; o plugin só **lê**.
- **Idempotência:** re-instalar reescreve o mesmo arquivo e o mesmo bloco no `tui.json`.
- **Falha segura:** se a API de slot não existir (host v1 sem suporte), o plugin não registra nada
  e apenas loga; nunca quebra a TUI.

## 6. O que fica para o construtor

- Fixar por **spike** a chamada v2 exata do slot e o primitivo de componente (`@opentui/solid`).
- Testes: contrato de registro (tui.json idempotente + marcador), uninstall limpo, painel filtra
  `gaara-*` e mostra modelo, sem OMO.
- Empacotar no GAARA: comando `gaara plugin …`, testes de install/uninstall, doc de uso.

## 7. Tamanho

**Pequeno projeto.** Primeiro passo = **spike descartável**: um plugin mínimo que registra uma
linha na sidebar e prova que renderiza neste host (v2.2.0/Orca). Sem isso, os tipos/forma v2 são
suposição. Depois: implementação real + testes.
