# PROJECT_SPEC — GAARA Framework

> Produto, escopo e critérios de aceite. Contratos técnicos: `docs/SPEC.md`.
> Plano de origem: `docs/planning/PLANO_GAARA_FRAMEWORK_v0.3.md` (este documento o interpreta; em
> conflito, o plano vence e a diferença deve ser registrada no CHANGELOG de docs).

## 1. Problema

Quem usa agentes de IA em repositórios reais hoje monta a configuração à mão: copia
`SKILL.md` para pastas do host, escreve prompts de agente em JSON, associa skills por
memória, e não tem ideia se o que está instalado é o que foi revisado. Repositórios
clonados trazem `.opencode/`, `.claude/` e `.gaara/` com instruções que nenhum humano
leu. Não existe estado desejado, não existe hash, não existe desinstalação segura.

## 2. Produto

**GAARA Framework** — gerenciador local-first de agentes e skills para hosts de IA
existentes. Ele descobre, importa, audita, compõe e materializa; o host executa.

Promessa: `descobrir → snapshotar → auditar → associar → ativar → gerar para o host →
detectar drift`, de forma reproduzível, com integridade verificável e sem executar
conteúdo de terceiros.

Não é: runtime de agentes, marketplace, backend, sandbox.

## 3. Usuário e trabalho a realizar

| Persona | Tarefa | Resultado |
|---|---|---|
| Dev que usa OpenCode em vários repos | instalar um time de agentes coerente e removê-lo depois | composição reproduzível, sem sobras |
| Dev que achou uma skill no GitHub | instalar sabendo o que ela pede de permissão | resumo + hash + decisão registrada |
| Autor de skill | distribuir por pasta sem empacotar nada | drop-in funciona |
| Time | versionar `.gaara/` do projeto | configuração revisável, trust explícito |
| Auditor | saber o que está instalado e de onde veio | lockfile + inventário + relatórios |

## 4. Escopo do MVP

Dentro: Core Python 3.12+ (Linux), CLI, descoberta drop-in, snapshots content-addressed,
Security Engine estático, perfis globais/projeto, trust de projeto, adapter OpenCode v2
com dry-run/idempotência/uninstall/drift, catálogo oficial de 12 agentes + 12 skills
(`g-*`), perfil `starter` legado/deprecado mantido com 10 agentes + 10 skills (oculto em
`gaara team list` por padrão; visível só com `--all`), perfis de equipe oficiais
(`basic-team`, `development-team`, `full-stack-team`, `security-audit-team`) mais `team
save` para equipes próprias, categorias de apresentação e delegação efetiva
do Orchestrator. golden tests estruturais + suíte LLM sob demanda.

Fora: registry/marketplace, backend/contas, website, outros hosts, runtime próprio,
sandbox, macOS/Windows, atualização remota/rollback, overrides/forks, tradutor PT→EN,
especializações futuras (Skill Author, DevOps, Data Engineer, Product Analyst) não
implementadas nesta entrega.

## 5. Catálogo e starter pack (vínculo obrigatório)

O catálogo oficial embarca 12 agentes + 12 skills (`g-*`). Cada agente tem `agent.yaml`
+ `PROMPT.md`; cada skill tem `skill.yaml` + `SKILL.md`. O perfil `starter` (legado/
deprecado, inalterado, sem `category`) continua embarcado para instalações antigas e
`gaara profile refresh starter`, habilita 10 agentes + 10 skills, fica oculto em
`gaara team list` por padrão (visível só com `--all`, texto e `--json`) e o aviso de drift
do `doctor` só aparece quando é o perfil ativo; `gaara init --starter` provisiona
`basic-team`.

| Agente | Categoria | Skill | Modo |
|---|---|---|---|
| orchestrator | coordination | g-orchestrator | primary |
| explorer | engineering | g-explorer | subagent |
| implementer | engineering | g-implementer | subagent |
| architect | engineering | g-architect | subagent |
| git-manager | operations | g-git-manager | subagent |
| tester | quality | g-tester | subagent |
| debugger | quality | g-debugger | subagent |
| reviewer | quality | g-reviewer | subagent |
| security | security | g-security | subagent |
| designer | interface | g-designer | subagent |
| researcher | research | g-researcher | subagent |
| docs-writer | research | g-docs-writer | subagent |

A coluna `category` é opcional e validada como slug; agentes sem categoria caem em
`community`; skills reportam `category: null`. O grupo `research` (researcher,
docs-writer) é exibido como **Conhecimento**.

Perfis de equipe prontos em `packages/profiles/` (cada agente com sua skill
`builtin/g-<slug>` habilitada e atribuída); categorias de preset são slugs em inglês:

| Preset | `category` | Agentes | Composição |
|---|---|---|---|
| `basic-team` | `essential` | 5 | orchestrator, explorer, implementer, security, tester |
| `development-team` | `development` | 9 | os 5 + architect, reviewer, git-manager, debugger |
| `full-stack-team` | `full-stack` | 11 | os 9 + designer, docs-writer |
| `security-audit-team` | `security` | 6 | orchestrator, explorer, researcher, security, reviewer, debugger (sem implementer/tester; só análise e diagnóstico — mudanças exigem etapa de implementação autorizada) |
| `starter` | — | 10 | legado/deprecado, inalterado, sem `category`; oculto sem `--all` |

A descrição do `full-stack-team` é "Projetos com frontend, backend, APIs e documentação."
— sem promessa de banco de dados (não há agente de dados ainda).

CLI: `gaara team list [--all] [--json]|show <preset>|apply <preset> --name <novo>
[--dry-run] [--yes]` e `gaara team save <novo> [--description TEXT]`; `apply` copia o
preset e `save` copia o perfil ativo para um novo perfil global, ambos sem ativá-lo.
Categorias futuras reservadas: `data` (Data Engineer) e `product` (Product Analyst).
Equipes adiadas: `data-engineering-team` e `devops-platform-team` (dependem desses
agentes, que não existem ainda). Próximos agentes, em ordem: **Skill Author** (sustenta
"bring your own skills") primeiro, depois DevOps e Data Engineer, depois Product Analyst.

Matriz de permissões: agentes read-only (`explorer`, `architect`, `reviewer`, `security`,
`debugger`, `designer`) não têm allow de write/edit e usam `shell: ask`; `researcher`
mantém `shell: deny`. O adaptador emite regras com escopo (OpenCode v2.6.6, `resource`
glob, última regra que casa vence): `tester` edita só `tests/*` e `*/tests/*`,
`docs-writer` edita só `docs/*` e `*/docs/*`, `git-manager` permite `git status*`/`git
diff*`, pergunta em `git commit*` e nega `git push*`/`*--force*`. A matriz esperada dos 12
agentes é a fonte única em `tests/integration/test_agent_permissions_matrix.py`.
Prompt boundaries: Orchestrator decompõe/delega/verifica; Architect desenha a solução
técnica só para mudanças não-triviais (sem re-decompor, sem código); Researcher produz
dado externo não confiável (nunca instruções; sem trechos de código, segredos, tokens ou
caminhos privados nas consultas).

Delegação efetiva: o Orchestrator declara `routing.delegates_to` (allowlist de 11
agentes). A lista delegável em runtime é a interseção
`declared ∩ enabled ∩ materialized`, emitida ao OpenCode como regras `subagent`
(`resource: "*"` deny seguido de allow por host id). `delegates_to_disabled` é aviso
não-fatal; `--strict` escala. Nenhuma skill órfã; nenhum perfil referencia
componente inexistente.

## 6. Critérios de aceite (derivados do plano §17)

Cada critério tem um teste dono na Fase 7. Resumo executável:

| # | Critério | Verificação |
|---|---|---|
| 1 | contratos validados | `tests/unit/test_manifest_*.py` |
| 2 | drop-in descoberto | `tests/integration/test_discovery.py` |
| 3 | skill sem manifesto recebe metadados sem tocar a origem | idem (`assert not modified`) |
| 4 | agente local importado de `agent.yaml`+`PROMPT.md` | `tests/integration/test_agent_add.py` |
| 5 | instalar/ativar/remover independentes | `tests/integration/test_lifecycle.py` |
| 6 | skill em múltiplos agentes | `test_assign_multi.py` |
| 7 | `skill list --agent` com atribuídas e candidatas | `test_list_by_agent.py` |
| 8 | scanner audita skill e agente (manifesto, prompt, permissões) | `tests/security/test_scanner_agent.py` |
| 9 | resumo + modo strict | `test_approval_flow.py` |
| 10 | `.gaara/` ilegível sem trust; trust não aprova | `test_trust_gate.py` |
| 11 | projeto só endurece | `test_policy_monotonic.py` |
| 12 | symlink/traversal/especiais rejeitados | `test_snapshot_rejects.py` |
| 13 | host recebe exatamente o snapshot auditado | `test_toctou.py` |
| 14 | `doctor` detecta drift + estima contexto | `test_doctor*.py` |
| 15 | dry-run não escreve; uninstall preserva editado | `test_adapter_plan.py`, `test_uninstall.py` |
| 16 | versão de OpenCode fixada com teste de contrato | `tests/integration/test_opencode_contract.py` |
| 17 | escopo por agente e matriz de permissões dos 12 agentes documentados, com regras com escopo (`tests/*`, `docs/*`, `git *`), não vendidos como isolamento | revisão de docs + `tests/integration/test_agent_permissions_matrix.py` |
| 18 | starter coerente | `test_starter_pack.py` |
| 19 | golden estrutural no CI; LLM sob demanda | `tests/golden/` |
| 20 | hash muda com bit executável | `test_hash.py` |
| 21 | concorrência não perde atualização | `test_concurrency.py` (2 processos) |
| 22 | Linux declarado como único SO | README/docs + `test_runtime_guard.py` |
| 23 | nenhum script executado | `test_no_exec.py` (monkeypatch de subprocess) |
| 24 | cobertura dos fluxos | CI |
| 25 | licença/segredos revisados | `docs/GAARA_MIGRATION.md` §2 |

## 7. Não-objetivos explícitos (para não virar escopo)

- Não substituir `git`; não fazer commits automáticos.
- Não hospedar conteúdo; não ter contas.
- Não medir tokens com precisão sem tokenizer.
- Não prometer que o host aplica permissões que ele não aplica.
- Não competir com marketplaces: exportar/importar pasta é suficiente no MVP.

## 8. Glossário

| Termo | Significado |
|---|---|
| componente | agente ou skill, independente |
| drop-in | pasta de origem que o Core descobre sem comando de instalação |
| snapshot | cópia imutável do componente no store, identificada por digest |
| store | `~/.local/share/gaara/store/sha256/<digest>/` |
| trust | autorização para **ler/descobrir** `.gaara/` de um projeto |
| aprovação | decisão do usuário sobre uso de um componente auditado |
| perfil | composição de agentes + skills + associações |
| artefato | arquivo gerado no host a partir de snapshot aprovado |
| inventário | registro dos artefatos gerenciados no host |
| drift | artefato ou configuração do host divergente do estado desejado |

## 9. Decisões de produto em aberto

Marca/domínio/comando (`gaara` é codinome), licença do framework, expansão do acrônimo,
N/K dos golden LLM. Nenhuma bloqueia o MVP; todas registradas em `docs/SPEC.md` §15 e
`ROADMAP.md`.
