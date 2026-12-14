# Agentes e skills: elevar as 6 skills finas + aprofundar os 10 prompts

> Design + plano para (a) levar as 6 skills restantes à forma dos porteiros e
> (b) dar aos 10 agentes um prompt com papel afiado e contrato de saída.

## Intent / why

O pack hoje tem dois níveis de qualidade. As skills flagship (`g-security` 244L+20 refs;
`g-reviewer/g-tester/g-debugger` ~65–69L + 4 refs) têm `SKILL.md` enxuto (regras
numeradas + anti-padrão + intent-router + contrato de saída) com a profundidade em
`references/`. As outras seis (`g-explorer`, `g-implementer`, `g-researcher`,
`g-designer`, `g-docs-writer`, `g-orchestrator`) são `SKILL.md` único e fino (25–38L),
sem regra numerada, sem router e sem contrato — funcionam no caso comum mas não têm
onde crescer.

Do lado dos agentes, os 10 `PROMPT.md` (25–39L, 3–4 seções) trazem o papel e as regras
essenciais, mas não dizem **o que NÃO é seu papel**, **como entregar** (contrato de
saída) nem **o que fazer na dúvida**. O resultado é comportamento correto porém
indistinto: cada agente sabe o que fazer e não até onde ir.

Este trabalho fecha a lacuna dos dois lados, mantendo a divisão: **prompt = quem você é
+ regras de comportamento + contrato de saída; skill = procedimento/playbook +
`references/`**. Nada duplicado entre os dois.

## Goals

- As 6 skills passam a ter os mesmos cinco títulos das porteiros: §1 Scope and limits,
  §2 Rules (numeradas `R1 —`… com o anti-padrão que cada uma evita), §3 Intent router
  (situação → `references/<file>.md`), §4 Output contract, §5 Action rule. Cada uma
  roteia para exatamente 2 references, que existem.
- Cada uma mantém a linha "caso comum = só o `SKILL.md`" no router.
- `description` enriquecida com gatilhos, **idêntica** em `SKILL.md` e `skill.yaml`.
- Cada um dos 10 `PROMPT.md` ganha `## Non-goals` e `## Output contract`, `Rules`
  afiadas, mantendo o preâmbulo `## Skill` e o "What to do". Alvo ~55–70L.
- Um teste estrutural hermético pina a forma das 6 skills e o contrato dos 10 prompts.
- `builtin-digests.json` regenerado para cada `builtin/g-*` e `builtin/<agente>` afetado.

## Non-goals

- Sem `scripts/` em nenhuma destas skills (são de julgamento/playbook, não scanners).
- Não reescrever `g-security` nem as skills flagship (`g-reviewer/g-tester/g-debugger`) —
  só os **prompts** dos agentes correspondentes entram (Lote 3).
- Não fundir prompt e skill; o pack exige os dois.
- Não mudar regras-base que já funcionam (menor diff, citar evidência, nunca afirmar um
  pass não visto, read-only onde aplicável).
- Sem conteúdo em PT no pack: skills e prompts em **inglês** (regra do pack).

## Anti-goals

- `SKILL.md` que incha (profundidade só em `references/`).
- Duplicar conteúdo entre prompt e skill, ou entre `SKILL.md` e suas references.
- Prompts genéricos que poderiam ser colados em qualquer agente.

## Constraints

- Python 3.12, host OpenCode; `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages`
  para descoberta do builtin.
- Gate por lote: `pytest -o addopts="" -q` verde, `ruff check .` + `ruff format --check .`
  limpos, `node --test src/gaara/plugin/opencode/agents.test.mjs` 27/27.
- `refresh` invalida aprovação → após mudança de conteúdo: `skill refresh` +
  `skill enable --yes` + `install` (o `install` sozinho materializa snapshot antigo).
- Worktree limpo e `origin/main == HEAD` antes de cada lote.

## Approaches

Recorte **skills + prompts** (escolhido). Duas decisões reais:

**1. Profundidade do prompt** — A enxuto (~35–45L: só `## Output contract` + Rules),
**B médio (~55–70L: + Non-goals + Output contract + anti-padrões + escalar-em-dúvida)**,
C fundir na skill (descartado: foge do pack). **Escolhido: B.**

**2. Lotes.** Um lote por grupo de papéis, cada um = skill + prompt dos agentes do grupo,
com review e sync próprios. **Escolhido: 3 lotes** (abaixo). Descartado: 6 de uma vez
(commits/review pesados) e "todos os 10 agentes de uma vez" (sem foco).

## Skeleton das skills (igual aos porteiros)

```
## 1. Scope and limits
## 2. Rules            (R1 — … cada uma com "Anti-pattern:")
## 3. Intent router    (situação → references/<file>.md; "caso comum = só este arquivo")
## 4. Output contract
## 5. Action rule
```

## Reference coverage (2 por skill)

| Skill | Reference | Cobre |
|---|---|---|
| `g-explorer` | `reading-strategy.md` | por onde começar e em que ordem ler (README/build/CI/testes), achar entry points, parar quando o caminho está claro, não ler em ordem alfabética |
| `g-explorer` | `output-map.md` | contrato do recon: 5–7 componentes + rota de leitura + símbolos-chave + convenções + evidência (`path:line`), perguntas abertas |
| `g-implementer` | `diff-minimization.md` | menor diff, YAGNI, casar estilo, editar função existente em vez de arquivo novo, não refatorar fora de escopo, marcar simplificação deliberada |
| `g-implementer` | `verify-before-done.md` | o menor check que prova a mudança, rodar lint/format, reportar comando + exit code, nunca afirmar pass não rodado |
| `g-researcher` | `source-quality.md` | credibilidade, primária×secundária, data/versão, viés do agregador, quando a fonte pode estar obsoleta |
| `g-researcher` | `citations.md` | formato de citação (URL), fato×inferência, cross-check em 2 fontes, recência, nunca fabricar fonte/quote/versão |
| `g-designer` | `heuristics.md` | heurísticas (Nielsen), hierarquia/layout, escala tipográfica e espaçamento, estados (vazio/erro/loading) |
| `g-designer` | `accessibility.md` | checklist WCAG: contraste, foco visível, navegação por teclado, labels, texto alternativo, alvo de toque |
| `g-docs-writer` | `structure.md` | Diátaxis (tutorial/how-to/reference/explanation); anatomia de README; um doc com um propósito |
| `g-docs-writer` | `accuracy.md` | ancorar no código, validar exemplos, changelog honesto, não documentar o que não existe |
| `g-orchestrator` | `decomposition.md` | reafirmar → decompor em passos mapeados a especialista → delegar 1 por vez → verificar o resultado |
| `g-orchestrator` | `routing.md` | qual especialista para quê; quando NÃO delegar; quando perguntar em vez de chutar |

`g-orchestrator` é o de menor alavancagem (o próprio prompt já carrega o grosso):
a skill fica leve, sem inventar processo novo.

## Contrato dos prompts (10 agentes, profundidade B)

Todos os 10 ganham a seção **`## Output contract`** e **`## Non-goals`**; `Rules`
recebem os anti-padrões do papel e a regra "pergunte em vez de chutar" onde couber.
Esboço por agente:

| Agente | Papel afiado | Non-goals (não é seu) | Output contract |
|---|---|---|---|
| `explorer` | recon read-only | não implementa, não testa, não instala | outline ordenado: o que é o repo, onde vive o código, símbolos, convenções, perguntas abertas |
| `implementer` | menor diff correto | não revisa, não re-arquiteta, não amplia escopo | diff + comando/exit code do check + simplificações deliberadas |
| `researcher` | fontes externas | não mexe em código local | briefing: pergunta, resposta, achados com URL, confiança, conflitos |
| `designer` | UI/UX e a11y | não implementa backend, não decide produto sozinho | decisão de design + rationale + critérios de a11y checados |
| `docs-writer` | docs ancoradas no código | não inventa feature, não altera comportamento | doc(s) escritos + o que foi validado contra o código |
| `reviewer` | review de mudança | não corrige (read-only salvo lint/testes) | achados `path:line` + severidade + menor fix + veredito |
| `tester` | planeja/roda verificação | não corrige o código sob teste | comando + exit code + contagem pass/fail + o que ficou de fora |
| `debugger` | reproduz e isola | não amplia escopo além da causa | repro + evidência + causa-raiz + menor fix + teste de regressão |
| `security` | review defensivo | nada ofensivo/pentest | resumo em linguagem simples, então cada achado (What it is / What it can harm / How to fix and prevent), prioridade P0–P3, próximo passo seguro, o que não foi checado |
| `orchestrator` | planeja e delega | não faz o trabalho do especialista | plano curto + passo delegado + verificação + relatório (sem achatar findings) |

## Structural tests

- `tests/integration/test_gatekeeper_skills.py` — adicionar as 6 ao `SKILLS` e ao
  `EXPECTED_REFS` (2 cada). O teste já exige: 5 títulos, `R1`, `Anti-pattern`,
  `description` idêntica `SKILL.md`↔`skill.yaml`, e cada reference roteada **e** presente
  (sem órfã). Vale para as 6 sem código novo.
- `tests/integration/test_agent_prompts.py` (novo) — para cada `packages/agents/*/PROMPT.md`:
  tem um H1, o preâmbulo `## Skill`, as seções `## Output contract` e `## Non-goals`, e
  `agent.yaml.description` não vazio. Hermético: só lê a árvore.
- `test_builtin_digests.py` — cobre os digests (nada novo).

## Digests, env real, landing

- Regen: `builtin/g-<skill>` das 6 e `builtin/<agente>` dos prompts mudados, via
  `pytest tests/integration/test_builtin_digests.py` (a falha imprime o digest novo).
- Env real (por lote aprovado, com **backup** antes): `skill refresh` + `skill enable --yes`
  + `install` para skills e agentes mudados; `doctor` deve fechar em 100/0.
- Landing: ao final, sincronizar descrições/references via `gaara-landing` (commit+push).

## Lotes

1. `explorer`, `implementer`, `researcher` — skill + prompt de cada.
2. `designer`, `docs-writer` — skill + prompt.
3. `orchestrator` — skill (leve) + prompt; e os prompts de `reviewer`/`tester`/
   `debugger`/`security` (skills já flagship: só o prompt).

Cada lote: implementer (1) + revisor novo → corrigir nits → gate → commit/push → sync env.

## Calls made (após o builder check)

- **Skill §4 × prompt `## Output contract`.** Não são a mesma coisa e não se restateiam:
  a **skill §4** guarda o formato autoritativo (o detalhe/rubrica que o procedimento
  produz); o **prompt `## Output contract`** descreve, no nível do papel, *o que este
  agente devolve* (a forma curta + os itens obrigatórios) e **aponta** para a §4 da
  skill, sem repetir o detalhe. É o mesmo padrão já usado pelos porteiros.
- **`security` prompt defere à skill.** O `## Output contract` do prompt de `security`
  **não** define formato concorrente: mantém a linha "o contrato da `g-security`
  prevalece" e só registra o papel + a regra contra achatar o relatório. A `g-security`
  (não editada) é a fonte do formato.
- **`EXPECTED_REFS` up-front, `SKILLS` por lote.** As 6 entram em `EXPECTED_REFS` de uma
  vez (2 refs cada); a lista `SKILLS` que o teste percorre cresce **um lote por vez**,
  para o gate ficar verde a cada lote (precedente dos porteiros).
- **Landing = passo final, opcional.** O `gaara-landing` é repo irmão com texto à mão em
  `src/data.js`; não consome `packages/` ao vivo. A sincronização é feita despachando o
  agente `gaara-landing` (edita `data.js`, roda build, commit+push), **depois dos 3 lotes**,
  fora do gate por lote.
- **`docs/USAGE.md`.** A nota que hoje cita só as 3 gatekeeper skills como donas de
  `references/` é atualizada no **Lote 3** (quando a 6ª skill entra), mantendo doc e pack
  consistentes.

## O que fica com o builder

- O fraseio exato de cada regra/reference e de cada seção de prompt (este doc diz a
  cobertura e o contrato, não o texto final).
- Onde exatamente cada reference corta para não repetir o `SKILL.md` nem as references
  irmãs.
- A decisão de enriquecer `description` (mantida idêntica entre `SKILL.md`/`skill.yaml`;
  `agent.yaml.description` pode ficar como está, o teste só exige não-vazio).
