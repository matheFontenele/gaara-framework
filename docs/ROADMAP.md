# ROADMAP — GAARA Framework

> Estado em 2026-12-08. Fases 0A/0B concluídas nesta rodada (0C é o próximo gate).

## Legenda

- ✅ concluído · 🟡 parcial (com pendência listada) · ⬜ não iniciado

---

## Fase 0A — Spike OpenCode + inventário da skill existente ✅ (com pendência de runtime)

| Entregável | Estado | Evidência |
|---|---|---|
| Versão + caminhos do host | ✅ | `docs/OPENCODE_SPIKE.md` §1 |
| Agente e skill mínimos, descoberta/parse | ✅ | §3–§4, `opencode debug agents/config` |
| Mapeamento de permissões/ferramentas/modelo | ✅ | §4 |
| Escopo de skills por agente | ✅ `native_per_agent` (config) | §5 |
| Inventário da Gaara | ✅ | `docs/GAARA_MIGRATION.md` |
| Golden scenarios + rubrica (estrutura) | ✅ | `tests/golden/` (4 cenários) |
| Licença/histórico/segredos | 🟡 | `docs/GAARA_MIGRATION.md` §2 — falta varredura completa de histórico |
| Execução real com modelo | ⬜ | sem credencial no ambiente; mover para 0C |

## Fase 0B — Contratos mínimos ✅

`PROJECT_SPEC.md`, `ARCHITECTURE.md`, `SPEC.md`, `SECURITY_MODEL.md`,
`OPENCODE_SPIKE.md`, `GAARA_MIGRATION.md`, `ROADMAP.md`.

Decisões fechadas: IDs/colisões, hash `gaara-tree-v1`, limites, store imutável,
trust (identidade = caminho canônico + remoto), política monotônica, lockfile JSON
canônico, inventário do host, mapeamento de IDs para o host, estado de auditoria.

## Fase 0C — Vertical slice OpenCode ⬜ (próximo)

Escopo mínimo executável, sem perfis completos e sem scanner completo:

1. `gaara skill enable <id>` num drop-in global: snapshot + hash + scan mínimo + resumo
   + confirmação.
2. Geração de artefato OpenCode a partir do snapshot aprovado.
3. Sessão real do host carrega a skill (`@id`) — **requer credencial de modelo**.
4. Agente com `deny` **não** carrega a skill negada (prova de enforcement).
5. Registrar `assign` como exposição, não isolamento.
6. Atualizar `SPEC.md`/matriz com o que a implementação revelar.

Critério de saída: fluxo reproduzível documentado e limitações confirmadas em runtime.
Se não houver modelo disponível, 0C fica bloqueada nesse item e o resto pode avançar.

## Fase 1 — Core: modelos, descoberta, store, trust ⬜

Ordem interna sugerida: `models` → `store` (hash + limites + rejeições) → `discovery`
→ `manifest` → trust.

Saída: descobrir, snapshotar, listar e validar sem host; hash determinístico com vetor
congelado; testes de symlink/traversal/limites/exec-bit.

## Fase 2 — Perfis, associações, resolver ⬜

Merge global→projeto, monotonicidade, `skill list --agent`, sugestões por tag,
dependências antes de ativar/remover.

## Fase 3 — Security Engine essencial ⬜

Regras `SEC-*`, severidade, redação, decisão e `carried_forward`, `strict`.
Calibrar contra `gaara-security` (21 scripts, `--online`) sem silenciar achados.

## Fase 4 — CLI e `doctor` ⬜

Todos os comandos + `doctor --context` + confirmações + exit codes.

## Fase 5 — Adapter OpenCode ⬜

`plan/apply/uninstall/inspect`, dry-run, idempotência, inventário, backup,
teste de contrato na versão fixada (`2.2.0`), matriz de capacidades.

## Fase 6 — Starter pack + migração da Gaara ⬜

5 agentes, 5 skills, associações; empacotar `builtin/gaara-security`; golden LLM
antes/depois; remover o symlink legado com instrução ao usuário.

## Fase 7 — Qualidade e release MVP ⬜

Cobertura dos 25 critérios, CI completo, docs de uso, licença/atribuições, release local.

---

## Riscos e gatilhos de replanejamento

| Risco | Sinal | Ação |
|---|---|---|
| Enforcement de `skill` não é confiável em runtime | 0C item 4 falha | cair para `prompt_referenced` documentado; nunca chamar de isolamento |
| `description` de 1,5 KB da Gaara polui contexto | `doctor --context` alto | avaliar `autoinvoke: false` + referência explícita |
| Colisão com plugin `oh-my-opencode-slim` no host real | install falha fechado | prefixo `gaara-` nos agentes; mapeamento no inventário |
| Scanner com muitos falsos positivos nos 21 scripts | calibração da Fase 6 | ajustar regras, nunca silenciar achado pontual |
| Escopo cresce (marketplace, outros hosts) | pedido externo | responder com este roadmap; não iniciar antes da Fase 7 |

## Decisões adiadas (não bloqueiam)

Marca/domínio/comando, licença do framework, N/K dos golden LLM, overrides/forks,
outros hosts, tradução PT→EN, runtime próprio.
