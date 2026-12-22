# ROADMAP — GAARA Framework

> Estado em 2026-12-21. Fases 0A–7 com core implementado (Fases 3 e 5 revisadas por
> segurança) + expansão do catálogo (Fases 1–6 do plano de catálogo concluídas; ver abaixo). MVP local/experimental entregue; publicação pública depende dos itens de
> licença/atribuição e da suíte golden LLM (sob demanda).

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

## Fase 0C — Vertical slice OpenCode 🟡 (implementado; validação de runtime pendente)

Escopo mínimo executável, sem perfis completos e sem scanner completo.

| Item | Estado |
|---|---|
| `gaara skill enable <id>`: snapshot + hash + scan mínimo + resumo + confirmação | ✅ |
| `gaara skill refresh`: novo snapshot invalida aprovação anterior | ✅ |
| `gaara install --host opencode [--dry-run]` a partir do snapshot aprovado | ✅ |
| `gaara doctor`: revalidação de store + inventário do host | ✅ |
| Artefato em `<opencode>/skills/<id>/` idêntico ao snapshot (bit executável preservado) | ✅ |
| Idempotência e recusa de destino não gerenciado | ✅ |
| Sessão real do host carrega a skill (`@id`) | ⬜ requer credencial de modelo |
| Agente com `deny` **não** carrega a skill negada (enforcement em runtime) | ⬜ idem |

Critério de saída: fluxo reproduzível documentado e limitações confirmadas em runtime.
A implementação está em `src/gaara/{store,security,registry,adapters/opencode,cli}` com
40 testes verdes; o que falta é apenas a prova com um modelo real.

## Fase 1 — Core: modelos, descoberta, store, trust ✅ (subset implementado)

Ordem interna sugerida: `models` → `store` (hash + limites + rejeições) → `discovery`
→ `manifest` → trust.

Saída: descobrir, snapshotar, listar e validar sem host; hash determinístico com vetor
congelado; testes de symlink/traversal/limites/exec-bit.

Implementado nesta rodada (subset sem perfis/adapters, que ficam na Fase 2/5):

- `models`: Pydantic v2 de `agent.yaml`/`skill.yaml` (`extra="forbid"`, enums,
  validação de IDs/tags/permissões, caminhos relativos sem escape).
- `manifest`: `load_agent`/`load_skill`, inferência de drop-in, `ManifestError` com
  códigos estáveis (`agent_manifest_required`, `missing_prompt`, `id_mismatch`, …).
- `trust`: identidade `sha256("gaara-project-v1"‖path‖git_remote)`, `trust.json` fora do
  repositório, `trust/untrust/status`, re-trust quando a identidade muda.
- `discovery`: raízes globais sempre legíveis; `.gaara/` só enumerado após trust;
  `.gaara` symlink rejeitado; colisão de IDs reportada, nunca resolvida em silêncio.
- CLI `agent add|list|enable` e `project trust|status|untrust`, além do slice 0C.
- 64 testes verdes (manifestos, gate de trust, fluxo de agente, colisão, exit codes).

## Fase 2 — Perfis, associações, resolver ✅ (core implementado; mutação de perfil fica na Fase 4)

Merge global→projeto, monotonicidade de política, `skill list --agent`, sugestões por tag
e dependências (`required_skills`/`routing.delegates_to`) verificadas como diagnóstico.

Implementado nesta rodada:

- `models`: `Policy`/`PolicyLimits` (tetos fail-closed de §4.2) e o schema de perfil
  (`ProfileModel`, `ProfileMeta`, `ComponentToggle`, `AssignmentEntry`), `extra="forbid"`.
- `profiles`: CRUD de perfis globais (`<config>/profiles/<name>.yaml`), leitura de
  `.gaara/profile.yaml` de projeto (sem impor trust), validação de nome/slug/host.
- `resolver`: `resolve` (camadas default → global → projeto confiável → overrides CLI),
  merge monotônico (`Policy.merge` mais restritivo + `policy_relaxation_attempt`),
  `project_disable_ignored`, `project_profile_untrusted`, `reference_missing`,
  `known_components`, `assigned_skills`, `candidate_skills` (interseção de tags) e
  `check_dependencies` (`dependency_missing`/`delegates_to_missing`).
- CLI: `skill list --agent [--profile]` (atribuídas + candidatas) e
  `profile list|show|validate` com mapeamento de exit codes.
- 113 testes verdes.

Adiado: comandos de mutação de perfil (`profile set`, `assign`/`unassign`) e a geração do
lockfile (`gaara.lock`) ficam na Fase 4/5; o `install` continua no caminho do registro.

## Fase 3 — Security Engine essencial ✅ (calibração fica na Fase 6)

Regras `SEC-*`, severidade, redação, decisão e `carried_forward`, `strict`.

Implementado nesta rodada:

- Catálogo completo de regras de conteúdo: `SEC-UNI/INJ/SH/SEC/NET/FS/OBF/SCR`, com
  `confidence` por achado e redação **global por linha** (qualquer linha que case com o
  padrão de segredo tem a evidência de *todos* os achados substituída por
  `<redacted len=N>`; `Authorization`/`Bearer` e payloads ofuscados inclusos).
- Regras de agente: `SEC-AGT-001` (ferramentas/capacidades/permissões amplas, inclui
  `write`), `SEC-AGT-002` (capability sem tool/permissão de apoio), `SEC-AGT-003`
  (`subagent: allow`).
- `ScanResult.findings_digest` (sensível ao conteúdo mesmo redigido via `raw_sha256`),
  `carry_forward`/`reassess` (aprovação carregada quando o ruleset muda sem achado
  novo/pior) e `decide` (balanço `balanced`/`strict` de §3.2).
- Fluxo CLI: `skill/agent enable|refresh` alimentam as regras de agente a partir do
  **snapshot** (nunca da fonte viva) e resolvem `strict` do perfil/projeto efetivo;
  confirmação em `strict` exige digitar o ID. Novo `gaara audit [--json] [--strict]`.
- Testes em `tests/security/` (regras, agente, redação, determinismo, carried-forward) +
  `tests/fixtures/security/`. 181 testes verdes.

Adiado: calibração contra `g-security` (21 scripts, `--online`) e expansão de
permissões não-ampla no `carry_forward` (limitação declarada, §8.3).

## Fase 4 — CLI e `doctor` ✅ (install/uninstall/`doctor --host` ficam na Fase 5)

Todos os comandos + `doctor --context` + confirmações + exit codes.

Implementado nesta rodada:

- Ciclo de vida: `agent|skill disable|remove [--force]` (remove recusa componente ainda
  referenciado por `assignments`/`required_skills`/`routing.delegates_to`; nunca apaga a
  origem), `skill assign|unassign` (edita o perfil ativo; recusa skill bloqueada; não
  habilita/instala).
- `init`, `list` (agentes+skills), `validate` (perfis em disco: schema/referências/
  dependências), `audit --all [--json]`.
- Perfis: `profile create|use` com **perfil ativo** (`get_active`/`set_active`); os
  comandos passam a resolver o perfil ativo por padrão (`--profile` sobrepõe).
- `doctor --context [--profile] [--project]`: estimativa aproximada por agente
  (`context_report.estimate`, ≈ bytes/4, rotulada como aproximação) + total do perfil e
  principais contribuintes.
- `enable` de agente emite avisos de dependência (não-fatal). 204 testes verdes.

Nota: `remove` considera referências de perfis globais; atribuições de perfil de projeto
não são verificadas sem `--project` (ajustar quando necessário).

## Fase 5 — Adapter OpenCode ✅ (enforcement de `skill: deny` em runtime ainda precisa de sessão real)

`plan/apply/uninstall/inspect`, dry-run, idempotência, inventário, backup,
teste de contrato na versão fixada (`2.2.0`), matriz de capacidades.

Implementado nesta rodada:

- `adapters/base.py` (contrato host-neutral: `DesiredState`/`DesiredAgent`/`DesiredSkill`/
  `Plan`/`PlannedOp`/`Drift`) e `adapters/opencode` reescrito: `plan` (puro) + `apply`
  idempotente + `uninstall` (remove só arquivo gerenciado e byte-idêntico; preserva drift;
  nunca remove as raízes `skills`/`agents`) + `inspect` (ok/missing/modified/orphan/
  unmanaged). ID mapping §2.3 com fallback de colisão de skill local; `host_id_for` e
  `resolve_skill_host_ids`.
- Materialização de **agente** (SPEC §14): frontmatter com `# gaara:managed …` como
  comentário YAML, `description` entre aspas (à prova de injeção), `skill: deny *` +
  `allow <id>` por associação, corpo do `PROMPT.md` verbatim do store. Evidência de host:
  `<!-- -->` antes do `---` quebra o parser do OpenCode v2.2.0 — confirmado com
  `opencode debug agents`; corrigido para comentário YAML interno.
- `install/uninstall/doctor --host opencode` na CLI, com `--dry-run`, lock `host.lock`
  (serializa mutação do inventário), `gaara.lock` (`--project`), e nota de confidencialidade
  (§5 do spike). `models.AgentManifest.mode`.
- Testes: `test_adapter.py` (25 no alvo), `test_opencode_contract.py` (artefato byte-exact
  + descrição hostil), `test_phase5.py`. **234 testes verdes**. Validação empírica do
  artefato gerado em `opencode v2.2.0` (`opencode debug agents`).

Adiado/limitação: enforcement real de `skill: deny` (carregar/não carregar) exige sessão
com modelo; mutação de inventário é serializada mas `plan`→`apply` não é atômico (backup
cobre o TOCTOU).

## Fase 6 — Starter pack + migração da Gaara ✅ (golden LLM sob demanda pendente)

starter pack com 10 agentes + 10 skills, associações; empacotar `builtin/g-security`;
golden LLM antes/depois; remover o symlink legado com instrução ao usuário.

Implementado nesta rodada:

- `gaara/builtin.py` + `discovery`: `builtin/*` descobertos **apenas** com
  `GAARA_PACKAGES_HOME` apontando para `packages/` (opt-in; não altera a suíte padrão nem
  os fluxos sem builtins). Autoria `user_authored`, escopo global; `builtin/foo` convive
  com `local/foo`; duplicata de slug builtin vira `id_collision`.
- Starter pack em `packages/`: 10 agentes (`orchestrator` primary + 9 subagents, com
  `routing.delegates_to`) e 9 skills autorais (`g-orchestrator`, `g-explorer`,
  `g-implementer`, `g-tester`, `g-researcher`, `g-reviewer`, `g-designer`, `g-debugger`,
  `g-docs-writer`). Manifests
  validam pelos modelos estritos.
- `builtin/g-security`: empacotado **verbatim** do commit de release `dae5746`
  (v3.18.0, MIT) via `git archive` — `SKILL.md` + `references/` + `scripts/` + assets de
  exemplo + `LICENSE`/`NOTICE` (49 arquivos, ~1,08 MiB, dentro dos limites §4.2); exclui
  `assets/config.json`, `adapters/`, `docs/`, `tests/`, `dist/`, `.git`. O pin é no commit
  de release (`dae5746`, HEAD do repo fonte no momento da atualização), não na árvore móvel.
- `packages/profiles/starter.yaml`: perfil com as associações obrigatórias
  (explorer→g-explorer, implementer→g-implementer, security→g-security, tester→g-tester,
  researcher→g-researcher, reviewer→g-reviewer, debugger→g-debugger,
  docs-writer→g-docs-writer, designer→g-designer, orchestrator→g-orchestrator).
- `packages/builtin-digests.json`: vetor congelado `gaara-tree-v1` dos builtins
  (20 na época; 24 entradas após `architect`/`git-manager` e suas skills — teste
  `test_builtin_digests.py` detecta drift). `doctor --host opencode` avisa o
  symlink legado `~/.config/opencode/skills/gaara` (detecção; remoção manual).
- 252 testes verdes.

Adiado: suíte golden **LLM** (N/K) exige credencial de modelo; CI cobre só a validação
estrutural (`tests/golden/`). Remoção do symlink legado é instrução ao usuário, não
automática. Empacotar `packages/` no wheel fica para a Fase 7.

## Fase 7 — Qualidade e release MVP ✅ (golden LLM e publicação pública pendentes)

Cobertura dos 25 critérios, CI completo, docs de uso, licença/atribuições, release local.

Implementado nesta rodada:

- **Rastreabilidade dos 25 critérios**: `docs/ACCEPTANCE.md` mapeia cada critério ao(s)
  teste(s) dono(s); o meta-teste `tests/acceptance/test_acceptance_map.py` falha se uma
  citação `caminho::teste` deixar de existir (anti doc-rot). Testes novos para os critérios
  sem dono: multi-agente (6), dry-run explícito (15), versão fixada (16), matriz de escopo
  (17), concorrência 2-processos (21), runtime-guard Linux (22), no-exec (23).
- **CI completo** (`.github/workflows/ci.yml`): `ruff check` + `ruff format --check` +
  `pytest`; gate de cobertura `pytest --cov=gaara` (`fail_under = 87`, medido ≈ 89%);
  guarda de ausência de segredos (`git ls-files` barra `dist/`, `build/`, `*.pem`,
  `*.key`, `.env`); job `package` que roda `python -m build` e exige wheel+sdist.
- **Docs de uso**: `docs/USAGE.md` (quickstart, referência de comandos, env, exit codes,
  notas de segurança) e `docs/RELEASE.md` (build local, artefatos, instalação, opt-in de
  builtins).
- **Licença/atribuições/segredos**: framework sob **MIT** (`LICENSE`, `pyproject`);
  `docs/THIRD_PARTY_NOTICES.md` (skill MIT + dados NVD + exclusões);
  `tools/scan_secrets_history.py` (varredura stdlib-only do histórico da skill) com
  resultado registrado em `GAARA_MIGRATION.md` §2.
- **Release local**: `__version__ = 0.1.0`; sdist carrega `packages/` (starter pack); wheel
  agora embarca o starter pack em `gaara/_packages` — builtins resolvem por padrão a partir
  dele, e `GAARA_PACKAGES_HOME` passa a **sobrescrever** o pack root (pack custom/dev).
  262 testes verdes.

Adiado: execução golden **LLM** (exige credencial, N/K) permanece sob demanda; publicação
pública (PyPI) depende de verificar termos NVD/DVWA e não é objetivo do MVP local.

---

## Catálogo, presets e delegação (plano `gaara-plano-catalogo-equipes-perfis.md`) ✅

Expansão do starter fixo para catálogo modular + equipes copiáveis (Fases 1–6 do plano).

- **Catálogo de 12 agentes + 12 skills:** `architect` (engineering) e `git-manager`
  (operations) adicionados com `agent.yaml`, `PROMPT.md` e skills padrão
  `g-architect`/`g-git-manager` (com `references/`); digests e baseline regenerados.
  O perfil `starter` permanece inalterado (10 agentes + 10 skills), porém legado/deprecado:
  oculto em `gaara team list` por padrão (visível só com `--all`, texto e `--json`),
  continua embarcado para `gaara profile refresh starter`, e o aviso de drift no `doctor`
  só aparece quando `starter` é o perfil ativo.
- **Categorias:** campo opcional `category` (slug validado) em `agent.yaml`
  (coordination, engineering, quality, security, interface, research, operations;
  `data` e `product` reservadas; fallback `community`); skills `category: null`.
  O grupo `research` (researcher, docs-writer) é exibido como **Conhecimento**.
  `profile.category` (slug opcional) agrupa os presets; presets usam slugs em inglês.
  Expostas em `gaara list --json` e na tabela de listagem; o plugin agrupa o painel pela
  ordem fixa.
- **Equipes oficiais + `gaara team`:** presets `basic-team` (`essential`, 5),
  `development-team` (`development`, 9: os 5 + architect, reviewer, git-manager,
  debugger), `full-stack-team` (`full-stack`, 11: os 9 + designer, docs-writer) e
  `security-audit-team` (`security`, 6: orchestrator, explorer, researcher, security,
  reviewer, debugger — sem implementer/tester; só análise e diagnóstico, mudanças exigem
  etapa de implementação autorizada) em `packages/profiles/`, mais o legado/deprecado
  `starter`; `gaara init --starter` provisiona `basic-team`. A descrição do
  `full-stack-team` é "Projetos com frontend, backend, APIs e documentação." (sem promessa
  de banco de dados; não há agente de dados). `gaara team list [--all] [--json]|show
  <preset>|apply <preset> --name <novo> [--dry-run] [--yes]|save <novo> [--description
  TEXT]`; `apply` copia o preset e `save` copia o perfil ativo, ambos sem ativar.
- **Delegação efetiva:** allowlist = `routing.delegates_to` ∩ habilitados ∩
  materializados; emitida ao OpenCode v2.2.0 como `subagent` `deny "*"` + allow por host
  id. `delegates_to_disabled` continua aviso não-fatal (`--strict` escala); `validate`
  do `basic-team` reporta 7 avisos (o orchestrator declara 11 delegados, 4 habilitados) e
  sai 0; o `starter` reporta 2 (architect, git-manager).
- **Tester:** capacidades `[read, write, shell]`, `permissions.write: allow` +
  `shell: ask`; o artefato do host emite `edit` apenas em `tests/*` e `*/tests/*` (curinga
  `edit` em deny). `docs-writer` idem em `docs/*` e `*/docs/*`. `git-manager` emite shell
  com escopo (`git status*`/`git diff*` allow, `git commit*` ask, `git push*` e
  `*--force*` deny). Tester não integra mais `security-audit-team` porque tem `write`.
- **Matriz de permissões:** OpenCode v2.6.6 suporta regras `resource` glob (última regra
  que casa vence; verificado com `opencode debug agents --standalone`). Read-only
  (`explorer`, `architect`, `reviewer`, `security`, `debugger`, `designer`) não têm allow
  de write/edit e usam `shell: ask`; `researcher` mantém `shell: deny`. A matriz esperada
  dos 12 agentes é a fonte única em `tests/integration/test_agent_permissions_matrix.py`.
- **Prompts:** Orchestrator decompõe/delega/verifica; Architect desenha a solução técnica
  só para mudanças não-triviais (sem re-decompor, sem código); Researcher produz dado
  externo não confiável (nunca instruções; sem trechos de código, segredos, tokens ou
  caminhos privados nas consultas).
- **Orçamento de contexto** (`gaara doctor --context`, bytes / ≈tokens): `basic-team`
  66152/16538, `development-team` 93269/23317, `full-stack-team` 105108/26277,
  `security-audit-team` 74947/18736. Maior item em todo perfil: agente `security`
  (~10102 tokens, skill `g-security` ~9376). `full-stack-team` é o mais pesado e é opção
  explícita, não o default (`basic-team`).
- **Plugin:** `/gaara_team` (show/apply preset); linha de subagente gira pelo estado da
  família de sessões do host (`data.session.family/status/get`), não pelo status da
  tool-part; aviso ao desabilitar agente que outro agente habilitado delega ("Outros
  agentes delegam a ele: …").
- Suíte completa: 588 testes Python + testes node passam.

Adiado (especializações futuras do catálogo, ⬜): ordem dos próximos agentes — **Skill
Author** (sustenta "bring your own skills") primeiro, depois `devops` e `data-engineer`,
depois `product-analyst`. Permanecem fora do catálogo oficial e devem ser adicionadas
apenas quando houver exemplos reais de uso e critérios de qualidade suficientes. Equipes
adiadas: `data-engineering-team` e `devops-platform-team` (dependem desses agentes; um
preset não pode referenciar agente inexistente). Equipes futuras: Product Discovery Team,
Backend & API Team, Data Analytics Team, Documentation Team.

Planejado (não implementado): **model tiers** — hint `lite|default|strong` nos presets,
com o usuário mapeando tier→modelo; nenhum id de modelo no pacote embutido.

## Riscos e gatilhos de replanejamento

| Risco | Sinal | Ação |
|---|---|---|
| Enforcement de `skill` não é confiável em runtime | 0C item 4 falha | cair para `prompt_referenced` documentado; nunca chamar de isolamento |
| `description` de 1,5 KB da Gaara polui contexto | `doctor --context` alto | avaliar `autoinvoke: false` + referência explícita |
| Colisão com plugin `oh-my-opencode-slim` no host real | install falha fechado | prefixo `gaara-` nos agentes; mapeamento no inventário |
| Scanner com muitos falsos positivos nos 21 scripts | calibração da Fase 6 | ajustar regras, nunca silenciar achado pontual |
| Escopo cresce (marketplace, outros hosts) | pedido externo | responder com este roadmap; não iniciar antes da Fase 7 |

## Decisões adiadas (não bloqueiam)

Marca/domínio/comando, N/K dos golden LLM, overrides/forks, outros hosts, tradução
PT→EN, runtime próprio. (Licença do framework: **resolvida — MIT**.)
