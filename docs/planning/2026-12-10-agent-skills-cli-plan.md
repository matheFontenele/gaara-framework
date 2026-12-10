# Plano — CLI agente-centrica para add/remove agente e skills (2026-12-10)

## Objetivo
Tornar fácil (a) adicionar/remover agentes e (b) atribuir/remover skills **por agente**.
CLI agora; painel do OpenCode depois. Sem mexer no motor (resolver/registry) — só orquestra
o que já existe.

## O que já existe (reuso, zero novo engine)
- `resolver.known_components(paths, project_root)` → `{id: KnownComponent}` (kind, tags, enabled, installed).
- `resolver.assigned_skills(effective, agent)` / `resolver.candidate_skills(...)` (sugestões por tag).
- `cli._assign(paths, skill, agent, profile, None, assign=bool)` → edita `assignments` no profile.
- `cli._enable(paths, id, yes=, strict=, project_root=, noun=, profile=)` → audit + habilita.
- corpo do `install` (plan/apply sob `host.lock`) → materializa no host.
- `cli._active_name`, `_resolve_effective`, `_merged`.

## Superfície nova (nested sob `agent`)
```
gaara agent skills list   <agent>   [--profile P] [--project DIR]
gaara agent skills add    <agent> <skill>... [--apply] [-y] [--strict] [--profile P] [--project DIR]
gaara agent skills remove <agent> <skill>...  [--profile P] [--project DIR]
```
- **list**: tabela das skills atribuídas (colunas: skill, enabled, installed, audit) + skills
  candidatas (tags) + **linha de lacunas** resumindo o que falta ("assign/enable/install").
- **add**: atribui cada skill (reusa `_assign`). Com `--apply`: habilita as ainda não-habilitadas
  (`_enable`) e materializa no host (install) **uma vez**.
- **remove**: desatribui cada skill (reusa `_assign` assign=False).

## Nomes curtos (IDs)
Helper novo `cli._resolve_ref(known, ref, kind) -> id`:
- match exato de id vence;
- senão casa pelo slug depois de `/` (`orchestrator` → `builtin/orchestrator`);
  - exatamente 1 → usa; ≥2 → erro listando candidatos; 0 → erro "unknown".
Aplicado **só** nos comandos novos. `skill assign/unassign` atuais ficam iguais.

## Refactor pequeno
Extrair o corpo do `install` para `_apply_to_host(paths, project_root, name)`; `install` e
`agent skills add --apply` chamam o mesmo. Comportamento do `install` inalterado.

## Tarefas (TDD)
- **T1** `_resolve_ref` + unit (exato, sufixo único, ambíguo, inexistente).
- **T2** `agent skills list` + lacunas + teste de integração.
- **T3** `agent skills add/remove` (assign/unassign) com nomes curtos + teste.
- **T4** `--apply` (enable + materializar) + factor do install + teste (tmp homes).
- **T5** docs (`USAGE.md`) + gate completo (ruff, pytest, node).

## Riscos / regras
- `--apply` dispara audit: skill `blocked`/`modified_since_audit` → sai `EXIT_SECURITY` com motivo.
- Ambiguidade de nome curto **sempre** erra — nunca adivinha.
- Atribuir ≠ habilitar ≠ instalar: o `list` deixa as três lacunas explícitas.
