# ARCHITECTURE — GAARA Framework

> Complementa `docs/SPEC.md` (contratos) e `docs/SECURITY_MODEL.md` (ameaças).
> Este documento responde "quem faz o quê e em que ordem", não "qual é o formato".

## 1. Forma geral

```
        ┌──────────────────────────── CLI (Typer + Rich) ───────────────────────────┐
        │  init · list · doctor · project · agent · skill · audit · profile · install │
        └───────────────────────────────────┬───────────────────────────────────────┘
                                            │  comandos → serviços (sem lógica na CLI)
        ┌───────────────────────────────────▼───────────────────────────────────────┐
        │                               CORE (puro)                                 │
        │                                                                           │
        │  discovery ─► manifest ─► store ─► security ─► resolver ─► profiles        │
        │      │            │         │          │           │           │           │
        │      └────────────┴─────────┴──────────┴───────────┴───────────┘           │
        │                              models (Pydantic) + lockfile + policy          │
        └───────────────────────────────────┬───────────────────────────────────────┘
                                            │  AdapterAPI (abstrata)
        ┌───────────────────────────────────▼───────────────────────────────────────┐
        │                    adapters/opencode  (único adapter no MVP)               │
        │  plan() → dry-run · apply(plan) · uninstall() · inspect() → drift          │
        └───────────────────────────────────────────────────────────────────────────┘
```

Regra de ouro: **o Core não conhece OpenCode.** Nenhum import de `adapters` fora de
`gaara/adapters/` e do wiring da CLI. Nenhuma string `opencode` fora do adapter e de
`context_report`/`doctor` (que recebem dados do adapter, não hardcode).

## 2. Módulos

| Módulo | Responsabilidade | Não faz |
|---|---|---|
| `models` | Pydantic v2 de manifesto, perfil, estado, achado, relatório, lockfile, trust. `extra="forbid"`, validadores de slug/caminho | I/O |
| `paths` | resolução XDG + override de teste; diretórios do host | cachear valores |
| `fsutil` | escrita atômica, `fsync` de diretório, `flock` com timeout | decidir política |
| `hashing` | `gaara-tree-v1` (framing binário, ordem por bytes, bit executável) | validar limites |
| `store` | snapshot determinístico, limites, rejeições, revalidação, imutabilidade | auditar |
| `registry` | descoberta em `<config>/skills`, registro por componente, lock de estado | copiar conteúdo |
| `discovery` | varredura de raízes globais + gate de `.gaara/`, proveniência, colisão de IDs | copiar conteúdo |
| `manifest` | parse/validação de `agent.yaml`/`skill.yaml`; inferência de metadados para skill sem manifesto | decidir ativação |
| `security` | scanner estático, regras, severidade, redação, comparação de achados, decisão/carried-forward | executar scripts |
| `trust` | identidade de projeto (path + remote), `trust.json` fora do repositório, `trust/untrust/status` | aprovar componentes |
| `timeutil` | timestamps RFC 3339 UTC (`Z`) para estado | decidir política |
| `resolver` | estado efetivo do perfil: merge global→projeto, precedência, monotonicidade, dependências, sugestões por tag | aplicar no host |
| `profiles` | CRUD de perfis globais/projeto, validação de referências | instalar |
| `lockfile` | serialização canônica, diff com estado | decidir |
| `context_report` | estimativa de contexto por agente/perfil (tokenizer do host ou proxy) | medir de verdade quando não há tokenizer |
| `adapters/base.py` | `AdapterAPI` (ABC) + dataclasses `InstallPlan`, `PlannedOp`, `InventoryEntry`, `Drift` | implementar host |
| `adapters/opencode` | tradução de perfil → arquivos, planejamento idempotente, apply/uninstall, drift, matriz de capacidades | ler origem viva |
| `cli` | parsing de argumentos, formatação Rich, confirmações, exit codes | lógica de decisão |

## 3. Fluxos

### 3.1 `skill enable <id>` para item `discovered` (fluxo único)

```
1 discovery.list() ................. id, source_path, provenance
2 store.snapshot(source) ........... valida caminhos/limites → digest → store imutável
3 security.scan(digest) ............ achados estáticos (nunca executa)
4 segurança: critical? ............. blocked → imprime, exit 1, fim
5 apresenta resumo + confirmação .. TTY obrigatório em modo interativo
6 profiles.enable(id) .............. só se hash == auditado
7 state.persist(component) ......... lock + escrita atômica
```

Falha em qualquer passo ⇒ nenhum estado parcial. O snapshot pode existir sem ativação
(é conteúdo, não decisão).

Passo 6 grava o **perfil** (fonte única de `enabled`, estado desejado); passo 7 persiste
os **fatos** no store (§4). `enable`/`disable` (`agent`/`skill`) escrevem
`~/.config/gaara/profiles/**` de forma atômica sob lock de perfil — nunca o store.
`gaara migrate` lê o `enabled` **legado** do store e o escreve no perfil (com backup);
`gaara profile refresh` reescreve o perfil a partir da cópia do pacote embutido (com
backup).

### 3.2 `install --host opencode`

```
resolver.effective(profile, project)
  → filtra enabled + approved (senão erro, nunca "instala assim mesmo")
  → adapter.plan(effective)            # puro: nenhuma escrita
      ↳ para cada componente: store.revalidate(digest)
      ↳ calcula host_id, destino, conteúdo gerado, content_sha256
      ↳ compara com inventário + fs → Create/Update/Remove/Noop/Conflict
  → dry-run? imprime plano e sai
  → adapter.apply(plan)                # backup + escrita atômica + inventário
  → lockfile.write()                   # após apply, com a geração que ficou no host
```

`enabled` vem do **perfil efetivo** (estado desejado), em interseção com os registros que
têm snapshot + aprovação; `install`/`list`/`validate`/`doctor` derivam o mesmo conjunto.
O store entra só como fonte de fatos (digest, auditoria, aprovação).

`apply` é idempotente: rodar duas vezes produz `Noop` em tudo.

### 3.3 `uninstall`

```
adapter.inspect() → entries
para cada entry: recalcular sha256 do arquivo
  == inventário → Remove
  != inventário → Preserve (drift), relatório pede decisão
nunca remover diretórios compartilhados (~/.config/opencode/skills, agents/)
```

## 4. Fronteiras de escrita

| Caminho | Quem escreve | Como |
|---|---|---|
| `~/.config/gaara/**` | `profiles`, `config` (`agent`/`skill` enable\|disable, `migrate`, `profile refresh`) | atômico + lock de perfil; é onde vive `enabled` (estado desejado) |
| `~/.local/share/gaara/store/**` | `store` | atômico, imutável |
| `~/.local/state/gaara/**` | `discovery`(estado), `security`(auditoria), `trust`, `inventory` | atômico + lock de estado; fatos apenas — **não** `enabled` |
| `<projeto>/gaara.lock` | `lockfile` | atômico + lock de projeto |
| `~/.config/opencode/**`, `<projeto>/.opencode/**` | **somente** `adapters/opencode` | backup + atômico + inventário |

O **perfil** é dono de `enabled` (estado desejado); o **registry** é dono dos fatos
(snapshot, hash, `audit`, aprovação, proveniência). `enable`/`disable` escrevem só o
perfil (atomic + lock); `migrate` lê o flag legado do store e grava o perfil (com
backup); `profile refresh` grava o perfil a partir da cópia do pacote (com backup).

Nenhum outro módulo escreve no host. Se precisar, a operação pertence ao adapter.

## 5. Direção de dependências

```
models  ◄── todos
store   ◄── security, resolver, cli
security◄── resolver, cli
resolver◄── cli, adapters
adapters◄── cli
```

- `models` não importa nada do projeto.
- `security` não importa `adapters` nem `cli`.
- `adapters/opencode` pode importar `store` (revalidar) e `models`; não pode importar
  `discovery` (não deve ver caminhos de origem).
- Ciclos são proibidos; teste de import (`tests/unit/test_import_graph.py`) na Fase 1.

## 6. Taxonomia de erros e exit codes

| Código | Classe | Uso |
|---|---|---|
| 0 | sucesso | — |
| 1 | erro de uso | argumentos inválidos, TTY ausente |
| 2 | validação | manifesto/perfil inválido, schema desconhecido |
| 3 | segurança | `blocked`, `approval_required` não resolvido |
| 4 | integridade | `modified_since_audit`, `store_corrupt` |
| 5 | conflito | colisão de ID, artefato não gerenciado no destino, drift |
| 6 | lock | timeout de lock |

`doctor` retorna 0 mesmo com problemas (é diagnóstico), mas o relatório lista severidades;
`doctor --strict` retorna 3 se houver problema de segurança.

## 7. Extensibilidade (sem over-engineering)

- **Novo host**: implementar `AdapterAPI` + matriz de capacidades. Nada mais.
- **Novo componente oficial**: adicionar pasta em `packages/`, manifesto, digest esperado.
- **Nova regra de scanner**: entrada declarativa (id, padrão, severidade, escopo);
  nenhuma regra hardcoded no meio do fluxo.
- **Novo tokenizer**: `context_report` escolhe por host; fallback `len/4` rotulado como
  aproximação.

O que **não** será construído: banco, servidor, daemon, scheduler, plugin system,
runtime de agentes. Se um requisito exigir isso, primeiro provar com arquivo.

## 8. Determinismo

- Toda listagem ordenada por `id` (bytes).
- Toda serialização canônica (SPEC §9).
- Nenhuma dependência de mtime, locale, `os.listdir` order, variável de ambiente não
  declarada.
- Teste de reprodutibilidade: mesma entrada ⇒ byte-idêntico, exceto `generated_at`
  (injetável para teste).

## 9. Fronteira catálogo → perfil → host

O pacote builtin (`packages/`) é a fonte do catálogo. Um componente percorre três estados
distintos, que não devem ser tratados como equivalentes:

1. **disponível no catálogo:** descoberto (builtin ou local) e pode ser adicionado.
2. **habilitado no perfil:** o usuário o incluiu na equipe ativa (`enabled` no perfil
   global ativo — fonte única de verdade).
3. **materializado no host:** o artefato foi gerado no OpenCode pelo `install`.

Os itens de catálogo adicionais (`architect`, `git-manager`, `g-architect`,
`g-git-manager`) seguem a mesma fronteira: são descobertos a partir de `packages/`, mas
**não** são habilitados automaticamente. O perfil `starter` (10 agentes + 10 skills, sem
`category`) permanece inalterado, porém legado/deprecado: fica oculto em `gaara team list`
por padrão (visível só com `--all`, texto e `--json`), continua embarcado para
`gaara profile refresh starter`, e o aviso de drift do `doctor` só aparece quando é o
perfil ativo. Os demais agentes entram pelos presets (`basic-team` 5, `development-team`
9, `full-stack-team` 11, `security-audit-team` 6) ou por `gaara agent enable`.

## 10. Fluxo de delegação efetiva

O Orchestrator declara o escopo de delegação em `routing.delegates_to` (allowlist). No
`install`, o resolver intersecciona essa allowlist com os agentes habilitados no perfil
efetivo e com os agentes materializados no mesmo install:

```
delegáveis = routing.delegates_to ∩ habilitados no perfil ∩ materializados no host
```

O resultado é emitido ao OpenCode v2.2.0 como regras de permissão do agente orchestrator:
uma regra curinga `action: subagent, resource: "*", effect: deny` seguida de uma regra
`allow` por host id de cada delegado efetivo (a última regra que casa vence).

- Agente declarado mas desabilitado ⇒ `delegates_to_disabled` (aviso, não erro; `--strict`
  escala).
- Agente declarado mas inexistente ⇒ `delegates_to_missing` (fatal, rc 2).
- Agente desabilitado nunca recebe delegação; agente habilitado mas não materializado não
  é anunciado como pronto.

## 11. Permissões, prompts e orçamento de contexto

Na matriz de permissões dos 12 agentes, os read-only (`explorer`, `architect`, `reviewer`,
`security`, `debugger`, `designer`) não têm allow de write/edit e usam `shell: ask`;
`researcher` mantém `shell: deny`. OpenCode v2.6.6 suporta permissões com escopo
(`resource` glob, última regra que casa vence; verificado com
`opencode debug agents --standalone`), então `adapters/opencode` emite regras com escopo:
`builtin/tester` edita só `tests/*` e `*/tests/*`, `builtin/docs-writer` edita só
`docs/*` e `*/docs/*`, `builtin/git-manager` permite `git status*`/`git diff*`, pergunta
em `git commit*` e nega `git push*`/`*--force*` (com o curinga `edit` em deny para os
agentes com escopo). A matriz esperada dos 12 agentes é a fonte única em
`tests/integration/test_agent_permissions_matrix.py`.

Fronteiras de prompt: Orchestrator decompõe, delega e verifica; Architect desenha a
solução técnica só para mudanças não-triviais (sem re-decompor, sem código); Researcher
produz dado externo não confiável (nunca instruções; sem trechos de código, segredos,
tokens ou caminhos privados nas consultas).

Orçamento de contexto estimado (`gaara doctor --context`, bytes / ≈tokens): `basic-team`
66152/16538, `development-team` 93269/23317, `full-stack-team` 105108/26277,
`security-audit-team` 74947/18736. O maior item em todo perfil é o agente `security`
(~10102 tokens, skill `g-security` ~9376); `full-stack-team` é o mais pesado e é opção
explícita, não o default (`basic-team`).
