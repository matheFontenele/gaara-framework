# Reviewer agent + code-review skill — design (2026-12-11)

## Intent

Adicionar um agente **Reviewer** (subagent) que revisa mudanças de código de forma
independente (correção, estilo, testes, manutenibilidade) — a maior lacuna do pack hoje:
o `implementer` escreve e ninguém revisa; o `security` só olha segurança.

## Escopo

1. **Novo agente** `packages/agents/reviewer/{agent.yaml,PROMPT.md}`
   - `mode: subagent`, `model: 9router/Alucom`, `tags: [coding, quality]`,
     `accepted_skill_tags: [review, coding, quality]`, `capabilities: [read, shell]`,
     `permissions: {shell: ask, network: deny}`.
2. **Nova skill** `packages/skills/code-review/{skill.yaml,SKILL.md}` (tags `[coding, quality]`).
3. `packages/agents/orchestrator/agent.yaml`: adicionar `builtin/reviewer` a
   `routing.delegates_to`.
4. **Wiring do pack**: `packages/profiles/starter.yaml` (enable reviewer + code-review;
   assignment reviewer→code-review), `packages/builtin-digests.json` (12→14),
   `tests/integration/test_builtin_digests.py` (EXPECTED_IDS),
   `tests/integration/test_starter_pack.py` (7 agentes, 6 skills owned).
5. Docs: README/ROADMAP (contagem do pack).
6. **Habilitar/instalar** no ambiente do usuário (confirmar antes).

## Decisões (aprovadas no chat)

- `read + shell` (roda lint/testes; `shell: ask`).
- Criar a skill `code-review`.
- Modelo `9router/Alucom`; `mode: subagent`.

## Notas técnicas

- **Sem mudança no adapter**: `shell: ask` não é emitido ao host (só `network`/`tools`),
  igual aos agentes atuais — o reviewer usa o default de shell do host.
- `tags` precisam ser oficiais (`coding`, `quality`); `accepted_skill_tags` não é validado
  contra o vocabulário oficial, então `review` é aceitável ali.

## Não-objetivos

- Auto-revisão no loop do implementer (é o orchestrator que enfileira).
- Emitir `shell`/`read` no host (fora do escopo decidido antes).

## Riscos

- Chaves/tool do host não mudam aqui; o risco é só de conteúdo do prompt/skill.
- Habilitar/instalar mexe no profile/host reais — confirmar antes.
