# DECISIONS — GAARA Framework

> Registro de decisões (briefing §7). Formato: data — decisão — justificativa — quem decidiu.
> Precedência de planos: briefing → plano principal (v0.2/v0.3) → plano de testes.

## Resolvidas

### 2026-12-10 — Licença do framework: MIT
- **Decisão:** MIT (arquivo `LICENSE`, campo `license` no `pyproject.toml`).
- **Justificativa:** compatível com a skill `gaara-security` (MIT) e com as skills externas
  do Superpowers (MIT); permissiva e sem fricção.
- **Quem:** dono do projeto.

### 2026-12-10 — Namespace de skills externas: `local/<slug>` + proveniência `git_checkout`
- **Decisão:** importar skills externas como `local/<slug>`, preservando a origem upstream
  (`git_checkout`) e registrando URL/commit/licença em `docs/SKILL_PROVENANCE.md`. Divergência
  do briefing T2 (que propõe `git/<slug>`) registrada.
- **Justificativa:** o contrato implementado (`ID_PATTERN = ^(builtin|local)/…`) aceita apenas
  `builtin|local`; `Provenance.git_checkout` já existe e é detectado quando a origem está em
  um checkout Git. Estender o namespace para `git/` exigiria mudar modelos, registry, mapeamento
  de ID para o host e testes — maior mudança, sem ganho de segurança no MVP. Menor mudança
  compatível com os princípios (briefing §2.13).
- **Quem:** orquestrador (implementação), sujeito a confirmação do dono.

### 2026-12-10 — Importação/auditoria em ambiente isolado
- **Decisão:** Etapas 1 e 3 do plano de testes (proveniência + importar/auditar) rodam em
  homes GAARA isolados (`/tmp/opencode/pilot/{config,data,state}`), sem tocar o store/host reais.
- **Justificativa:** piloto reversível e sem poluir o setup real; alinhado a T11 (ambiente
  descartável) e briefing §2.5.
- **Quem:** orquestrador.

## Pendentes (dependem do dono — briefing §7)

| ID | Decisão | Recomendação | Status |
|---|---|---|---|
| D1 | `git-safe` entra no starter do MVP? | Não; candidata no piloto, associada ao Orchestrator com uso restrito. | aberto |
| D2 | Superpowers `verification`/`test-driven-development` substituem as próprias `verification`/`test-strategy` ou convivem? | A/B no piloto; decidir no starter (PT Etapa 6). | aberto |
| D4 | Repositório real não crítico do piloto (com histórico de bugs corrigidos p/ Cenário C) e nível de acesso. | owner escolhe; worktree/branch isolado. | aberto |
| D5 | Modelo(s) e orçamento da avaliação; K de repetições e limiares (T9). | fixar modelo/params por rodada; K≥3. | aberto |
| D6 | Quem pontua o piloto | humano às cegas; LLM-juiz de modelo diferente só com amostra conferida. | aberto |
| D7 | Defaults do scanner (`balanced`/`strict`) e severidades iniciais | propor na Etapa de contratos com fixtures benignas/maliciosas. | em aberto |