# Researcher (web) agent + adapter tools/network — design (2026-12-11)

## Intent

Adicionar um agente **Researcher** (subagent) que pesquisa fontes externas (web) e
ensinar o adapter do OpenCode a emitir `tools` + permissão de **rede**, para que o web
funcione de fato no agente gerado.

## Escopo

1. **Adapter** (`src/gaara/adapters/opencode/__init__.py`, `.../base.py`)
   - `DesiredAgent` ganha `tools: tuple[str, ...] = ()` e `network: str | None = None`.
   - `_desired_state` lê `tools` e `permissions.network` do manifest do agente.
   - `_agent_artifact` emite, depois do `model`:
     - `tools:` com `  <name>: true` para cada tool;
     - `permission:` com `webfetch`/`websearch` = efeito, quando `network` existir.
   - **Retrocompatível**: agente sem `tools`/`network` gera exatamente o arquivo de antes.
2. **Novo agente** `packages/agents/researcher/{agent.yaml,PROMPT.md}`
   - `mode: subagent`, `model: 9router/Alucom`, `tags: [research, web]`,
     `accepted_skill_tags: [research, web]`, `capabilities: [read, network]`,
     `tools: [webfetch, websearch]`, `permissions: {network: allow, shell: deny}`.
3. **Nova skill** `packages/skills/web-research/{skill.yaml,SKILL.md}` (tags `[research, web]`).
4. `packages/agents/orchestrator/agent.yaml`: adicionar `builtin/researcher` a
   `routing.delegates_to`.
5. **Habilitar/instalar** no ambiente do usuário: `gaara agent enable builtin/researcher
   --yes --apply`, atribuir a skill (`agent skills add researcher web-research`).

## Decisões (aprovadas no chat)

- Estender o adapter (tools + rede) — não só o manifest.
- Modelo: `9router/Alucom`.
- Criar a skill `web-research`.
- Adapter emite **só** `tools` + `network` (não mapeia shell/read/write → não mexe no
  comportamento dos agentes atuais).

## Dados / API

- OpenCode frontmatter aceita `tools: {<name>: boolean}` e
  `permission: {webfetch, websearch: allow|ask|deny}` (agente `AgentConfig`).
- GAARA: `permissions` = `{shell|network|...: allow|ask|deny}`; usamos apenas `network`.
- Mapeamento: `tools: [webfetch, websearch]` → `tools: {webfetch: true, websearch: true}`;
  `permissions.network: allow` → `permission: {webfetch: allow, websearch: allow}`.

## Componentes e arquivos

1. `src/gaara/adapters/base.py` — campos novos em `DesiredAgent`.
2. `src/gaara/adapters/opencode/__init__.py` — `_agent_artifact` (emissão) e
   `src/gaara/cli/__init__.py::_desired_state` (popula).
3. `packages/agents/researcher/` (agent.yaml + PROMPT.md).
4. `packages/skills/web-research/` (skill.yaml + SKILL.md).
5. `packages/agents/orchestrator/agent.yaml` (routing).
6. Testes: `tests/unit/test_adapter.py` (artifact com/sem tools+network);
   `tests/integration/...` (install do researcher materializa com `webfetch`).
7. Docs: `docs/USAGE.md` / README se citar o roster; ROADMAP opcional.

## Não-objetivos

- Mapear shell/read/write no host (só `network`).
- Garantir o runtime do `webfetch` (só a presença no agente gerado; verificação empírica).
- Testes de rede reais.

## Riscos

- Chaves exatas de `tools`/`permission` do host: verificar empiricamente
  (`opencode debug agents` / smoke) antes de afirmar que funciona.
- Habilitar/instalar mexe no **profile e host reais** do usuário — confirmar antes de rodar.
- `shell: deny` no researcher: como não emitimos `permission.bash`, isso não vai ao host
  (o researcher herda o default do host para shell). Documentar.
