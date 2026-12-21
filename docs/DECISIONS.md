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

### 2026-12-21 — `starter` mantido intacto; presets são cópias independentes
- **Decisão:** o perfil `starter` permanece com seus 10 agentes + 10 skills (legado,
  inalterado). Os presets oficiais (`basic-team`, `development-team`, `full-stack-team`,
  `security-audit-team`) são perfis separados em `packages/profiles/`, copiados para um
  perfil global novo via `gaara team apply`.
- **Justificativa:** usuários que já instalaram `starter` não podem ter o significado do
  perfil alterado silenciosamente; um `init --starter` idempotente não pode substituir
  personalizações. Copiar o preset mantém o perfil do usuário independente do arquivo
  embutido (atualizar o pacote não altera perfis já personalizados).
- **Quem:** implementação de catálogo (F4), sujeita a confirmação do dono.

### 2026-12-21 — `gaara team apply` copia o preset sem ativar
- **Decisão:** `gaara team apply <preset> --name <novo>` cria
  `<config>/profiles/<novo>.yaml` a partir do preset, valida nome e componentes, recusa
  sobrescrever perfil existente (rc 5) e **não** troca o perfil ativo nem materializa no
  host; o usuário roda `gaara profile use <novo>` e `gaara install` em seguida.
- **Justificativa:** aplicar um modelo não deve mudar a equipe ativa por efeito colateral;
  mantém o fluxo reversível e explícito (dry-run, confirmação, `--yes`).
- **Quem:** implementação de catálogo (F4).

### 2026-12-21 — Nenhum preset obrigatório; o catálogo oferece especializações
- **Decisão:** os presets são modelos copiáveis e opcionais. O usuário pode ignorar
  presets, montar o próprio perfil com `gaara agent enable|disable` e associar skills como
  quiser; os agentes `architect`/`git-manager` entram no catálogo, não são habilitados
  automaticamente em `starter`.
- **Justificativa:** organizar o catálogo não obriga o uso de um preset nem de todos os
  agentes; o valor está na composição e controle, não em carregar o catálogo inteiro.
- **Quem:** implementação de catálogo (F1–F4).

### 2026-12-21 — Categoria é campo opcional (slug) com fallback `community`
- **Decisão:** `category` é opcional em `agent.yaml`, validado como slug
  (`^[a-z0-9]+(-[a-z0-9]+)*$`); ausente ⇒ `community` na listagem. Não sobrecarrega
  `tags` (que seguem para recomendação de skills). Skills reportam `category: null`.
- **Justificativa:** metadado explícito e validado é mais estável que inferir grupo de
  nomes/descrições; componente externo sem categoria continua válido.
- **Quem:** implementação de catálogo (F3).

### 2026-12-21 — Delegação efetiva: `declared ∩ enabled ∩ materialized`
- **Decisão:** `routing.delegates_to` segue como o allowlist declarado pelo agente. A lista
  delegável em runtime é a interseção com os agentes habilitados no perfil efetivo e
  materializados no mesmo install; emitida ao OpenCode v2.2.0 como regra `subagent`
  `deny "*"` + uma `allow` por host id. `delegates_to_disabled` é aviso não-fatal;
  `--strict` escala; `delegates_to_missing` é fatal (rc 2).
- **Justificativa:** a lista estática no prompt não pode fazer o Orchestrator chamar um
  agente desativado; a interseção preserva compatibilidade com o manifesto e usa a
  semântica de perfil/host já existente. Desativação intencional não invalida o perfil em
  modo normal.
- **Quem:** implementação de delegação (F5).

### 2026-12-21 — Equipes oficiais `*-team`, `team save` e categorias do perfil
- **Decisão:** os presets passam a ser `basic-team` (`essencial`, 5 agentes),
  `development-team` (`desenvolvimento`, 8), `full-stack-team` (`desenvolvimento-completo`,
  11) e `security-audit-team` (`seguranca`, 7); `minimal`/`development`/`full-stack`
  deixam de existir. `starter` fica como legado no pacote. `gaara init --starter` provisiona
  `basic-team`. Novo `gaara team save <nome> [--description TEXT]` copia o perfil ativo
  para um novo perfil global (nunca sobrescreve, não ativa). `profile.category` é slug
  opcional.
- **Justificativa:** um conjunto pequeno de equipes oficiais com `category` é o que o
  catálogo de 12 agentes sustenta sem referenciar agentes inexistentes; `team save` deixa o
  usuário promover a equipe que montou para um perfil reutilizável. `data-engineering-team` e
  `devops-platform-team` ficam adiadas até existirem os agentes DevOps/Data Engineer.
- **Quem:** implementação de catálogo (F4/F6), sujeita a confirmação do dono.

## Pendentes (dependem do dono — briefing §7)

| ID | Decisão | Recomendação | Status |
|---|---|---|---|
| D1 | `git-safe` entra no starter do MVP? | Não; candidata no piloto, associada ao Orchestrator com uso restrito. | aberto |
| D2 | Superpowers `verification`/`test-driven-development` substituem as próprias `verification`/`test-strategy` ou convivem? | A/B no piloto; decidir no starter (PT Etapa 6). | aberto |
| D4 | Repositório real não crítico do piloto (com histórico de bugs corrigidos p/ Cenário C) e nível de acesso. | owner escolhe; worktree/branch isolado. | aberto |
| D5 | Modelo(s) e orçamento da avaliação; K de repetições e limiares (T9). | fixar modelo/params por rodada; K≥3. | aberto |
| D6 | Quem pontua o piloto | humano às cegas; LLM-juiz de modelo diferente só com amostra conferida. | aberto |
| D7 | Defaults do scanner (`balanced`/`strict`) e severidades iniciais | propor na Etapa de contratos com fixtures benignas/maliciosas. | em aberto |