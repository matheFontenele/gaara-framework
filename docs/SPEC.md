# SPEC — contratos consolidados do GAARA (v1)

> Documento único de contratos (substitui `AGENT_SPEC`, `SKILL_SPEC` e `MANIFEST_SPEC`).
> Escopo: MVP, Linux/macOS/Windows (macOS e Windows experimentais), host OpenCode v2.2.0.
> Estado: **rascunho implementável** — decisões marcadas `[OPEN]` ainda podem mudar sem
> quebrar a implementação; tudo o mais é normativo para a Fase 1.

## 1. Convenções gerais

| Tema | Regra |
|---|---|
| Encoding de arquivos | UTF-8 estrito; BOM é rejeitado com erro explícito |
| Novas linhas | LF; CRLF é preservado no conteúdo (faz parte dos bytes e do hash) |
| Números de schema | `schema_version: 1` (inteiro). Schema desconhecido ⇒ rejeitar |
| Chaves YAML desconhecidas | rejeitar (`extra="forbid"` no Pydantic) — falhar fechado |
| Datas | RFC 3339 UTC (`2026-12-08T12:00:00Z`) |
| Caminhos | POSIX, relativos ao componente, normalizados (`pathlib.PurePosixPath`) |
| Slug | `^[a-z0-9]+(-[a-z0-9]+)*$`, 1–64 caracteres |
| Vocabulário de tags oficiais | fechado (§7); tags locais livres, recomendadas como `user:<slug>` |

## 2. Identidade de componentes

### 2.1 Gramática de ID

```
id        = origin "/" slug
origin    = "builtin" | "local"
```

- `builtin/*`: componentes do pacote inicial, embarcados na wheel em `gaara/_packages`
  e cobertos por teste e por hash esperado no código. Resolvem-se do pacote embarcado
  por padrão; `GAARA_PACKAGES_HOME` sobrepõe essa raiz (pack custom/dev).
- `local/*`: tudo que o usuário importou ou deixou em diretório drop-in — **inclusive**
  o que veio de `.gaara/` de projeto confiado. A procedência distingue os casos (§3).

### 2.2 Colisão

- Dois componentes `local/<slug>` com o mesmo slug ⇒ **erro** na descoberta, com sugestão
  de renomear; nunca sobrescrever.
- Ordem de precedência em caso de mesmo slug em escopos diferentes (global × projeto):
  projeto **não** sobrescreve global; a colisão é reportada e ambos aparecem com o
  escopo (`scope: global|project`) na listagem. `[OPEN]` revisar se o projeto deve poder
  sombrear global explicitamente (`shadow: true`).

### 2.3 Mapeamento para o host

IDs GAARA não são usados literalmente no host (contêm `/`). O adaptador aplica:

| Componente | ID no host |
|---|---|
| agente `builtin/<slug>` | `gaara-<slug>` |
| agente `local/<slug>` | `gaara-local-<slug>` |
| skill `builtin/<slug>` | `<slug>` |
| skill `local/<slug>` | `<slug>` se livre; senão `gaara-local-<slug>` |

O mapeamento efetivo é registrado no inventário do host (§10) e no lockfile (§9).
Colisão com artefato **não gerenciado** ⇒ install falha fechado.

## 3. Origem e procedência

```yaml
origin: builtin | local          # técnica
scope: global | project          # onde foi encontrado
provenance: user_authored | unknown | git_checkout
```

| Situação | `provenance` |
|---|---|
| Componente do repositório oficial | `user_authored` (mantido pelo projeto) |
| Diretório drop-in global sem `.git` | `user_authored` |
| Diretório com `.git` e remoto configurado | `git_checkout` |
| Qualquer componente sob `.gaara/` de projeto | `unknown` (sempre) |

Regras:

- `.git/` **nunca** entra no snapshot nem no hash. Coletar apenas `remote.origin.url`
  normalizado (remover credenciais via `urllib.parse`) como metadado de proveniência.
- `git_checkout` não implica conteúdo malicioso; implica **não** classificar como
  autoria local confiável.

## 4. Snapshot e hash canônico (`gaara-tree-v1`)

### 4.1 Regras de inclusão

Incluído: arquivos regulares dentro da raiz do componente.
Excluído: `.git/` (e demais metadados VCS documentados em §4.4), **diretórios vazios**,
mtime, uid, gid, ACLs e xattrs — nenhum deles afeta o hash.

Rejeitado (falha fechada, sem truncar): symlinks (para dentro ou fora),
sockets/FIFOs/devices, caminhos absolutos, `..` após normalização, qualquer caminho que
escape da raiz após resolução, nomes com NUL, profundidade > 12. Hardlinks são rejeitados
(`st_nlink != 1`), exceto para o pack de builtins first-party (`component.id` sob
`builtin/*`), que pode ser instalado via `uv` (hardlinks do cache).

### 4.2 Limites (defaults do MVP)

| Limite | Default | Chão | Teto |
|---|---|---|---|
| Arquivos por componente | 500 | 1 | 500 |
| Bytes totais | 26 214 400 (25 MiB) | 1 | 25 MiB |
| Bytes por arquivo | 5 242 880 (5 MiB) | 1 | 5 MiB |
| Profundidade de diretórios | 12 | 0 | 12 |

Política global pode reduzir; projeto pode reduzir mais; **ninguém** pode aumentar
acima do teto (valores do teto estão no Core e não são configuráveis).

### 4.3 Digest

```
digest = SHA-256( HEADER || u32be(count) || entry_1 || … || entry_n )
HEADER  = b"gaara-tree-v1\x00"
entry   = u32be(len(path_utf8)) || path_utf8 || 0x01 || u64be(size) || exec_byte || content
exec_byte = 0x01 se (mode & 0o100) != 0 no POSIX, senão 0x00
path_utf8 = caminho relativo normalizado, separador "/", sem "./" inicial
count     = número de arquivos incluídos
```

- Entradas em ordem lexicográfica dos **bytes** de `path_utf8` (não ordem de locale).
- Comprimentos prefixados ⇒ framing não ambíguo, independente do conteúdo.
- Vetor de teste: gerado pela implementação e congelado em
  `tests/fixtures/hash/gaara-tree-v1.json` (valores `digest_exec` e `digest_plain`;
  teste `tests/unit/test_hashing.py::test_frozen_vector`).
- O digest faz hash dos **bytes em checkout**: arquivos texto saem em LF via
  `.gitattributes` (`* text=auto eol=lf`). O `exec_byte` é POSIX-only (no Windows o bit
  de execução não é significativo e o teste do vetor congelado é pulado em `win32`),
  então o vetor de `builtin-digests.json` é computado em POSIX e um snapshot Windows
  pode diferir no `exec_byte`.

### 4.4 Ignorados documentados

`.git/`, `.hg/`, `.svn/`, `.bzr/`, `__pycache__/`, `.DS_Store`. Nada além disso é ignorado
sem regra explícita; arquivos grandes/estranhos são rejeitados por limite, não omitidos.

## 5. Store content-addressed

```
~/.local/share/gaara/store/sha256/<digest>/<caminhos relativos do componente>
```

- Gravação atômica: escrever em `<digest>.tmp.<pid>/`, `fsync` de cada arquivo e do
  diretório, `os.replace` para `<digest>/` (rename de diretório é atômico quando o
  destino não existe), `fsync` do pai.
- O store é **imutável**: se `<digest>/` existe, revalidar o digest antes de reutilizar;
  divergência ⇒ corrupção ⇒ erro (`store_corrupt`), nunca reparo silencioso.
- Revalidação de hash é obrigatória: (a) ao importar, (b) antes de cada `install`,
  (c) em `doctor --all`. Falha ⇒ `modified_since_audit`.
- O store guarda **conteúdo**, não manifesto. Manifestos ficam em
  `~/.local/state/gaara/components/<id>.json` (ver §6.4).

## 6. Manifestos

### 6.1 `agent.yaml` (obrigatório para agentes locais)

```yaml
schema_version: 1
id: local/meu-agente          # opcional se o diretório já define o slug; deve casar se presente
name: Meu Agente
version: 0.1.0                # versão local declarada (PEP 440 recomendado, não exigido)
description: >-
  Uma linha sobre o papel do agente.
category: engineering         # opcional; slug (§1); fallback "community" na listagem
prompt: PROMPT.md             # caminho relativo dentro do componente
author: Nome <email>          # opcional
license: MIT                  # opcional, recomendado
tags: [implementation, coding]
accepted_skill_tags: [coding, testing]
tools: [read, grep, edit]     # nomes de ferramenta declarados
capabilities:                 # capacidades abstratas (mapeadas pelo adaptador)
  - read
  - write
permissions:                  # declarativo → vira regra do host no v2 (§14); o GAARA não é sandbox
  shell: ask
  network: deny
required_skills: []
recommended_skills: [local/minha-skill]
routing:
  delegates_to: [local/outro]  # opcional
compatibility:
  hosts: [opencode]
community:
  discussion_url: null
```

Regras: `prompt` deve existir e residir dentro do componente; `capabilities` ⊆
`{read, write, shell, network, mcp, subagent}`; `permissions` só pode conter
`allow|ask|deny`; `routing.delegates_to` precisa apontar para agentes do mesmo perfil
(validado no resolver, não no manifesto). `category` é opcional e, se presente, precisa
casar o padrão de slug (§1) — não é tag; agentes sem categoria aparecem como `community`
na listagem e skills reportam `category: null`. Valores usados no catálogo builtin:
`coordination`, `engineering`, `quality`, `security`, `interface`, `research`
(rótulo de exibição **Conhecimento**; researcher e docs-writer), `operations`. As
`permissions` declaradas **não** são sandbox
do GAARA: o adaptador as traduz em regras efetivas do host no v2 (§14); no v1 o host as
ignora. `mcp` não tem ação equivalente no host (no-op).

A ação de host `edit` (o `write` do host) é **derivada** quando o manifesto não declara
`permissions.write`: com a capability `write` → `edit: allow`; sem ela → `edit: deny` — assim
um agente sem `write` nunca herda o `edit: allow` implícito do host. Uma `permissions.write`
declarada (deny/ask/allow) **vence** a derivação. Limite honesto: `edit: deny` + `shell: ask`
**não** é read-only absoluto — um comando de shell aprovado pode escrever via redirecionamento;
read-only duro exige `shell: deny` (como o researcher).

### 6.2 `skill.yaml` (opcional)

```yaml
schema_version: 1
id: local/minha-skill         # opcional
name: Minha Skill
version: 0.1.0                # opcional
description: ...
entrypoint: SKILL.md          # default
tags: [security, appsec]
files: []                     # opcional; se presente, deve ser subconjunto do snapshot
scripts: [scripts/check.py]   # declaração; nunca implica execução
permissions:
  network: deny
compatibility:
  hosts: [opencode]
author: null
license: null
```

Sem manifesto, o Core gera um registro com `id: local/<slug>`, `name` e `description`
inferidos do frontmatter de `SKILL.md` (ou do primeiro título `#`), `entrypoint:
SKILL.md`, `version: null`, `tags: []`. **Nunca** escrever nada na pasta de origem.

### 6.3 Regras de inferência (skill sem manifesto)

`name` ← `name` do frontmatter → primeiro `# Título` → slug.
`description` ← `description` do frontmatter → primeira linha não vazia após o título
(≤ 200 chars) → `null`. Skill com `description: null` continua válida no Core, mas o
adaptador avisa que o host não a anunciará ao modelo.

### 6.4 Registro de componente (estado)

`~/.local/state/gaara/components/<origin>__<slug>.json` (nome com `/` → `__`):

```json
{
  "schema_version": 1,
  "id": "local/minha-skill",
  "kind": "skill",
  "name": "Minha Skill",
  "version": null,
  "description": "...",
  "origin": "local",
  "scope": "global",
  "provenance": "user_authored",
  "source_path": "/home/u/.config/gaara/skills/minha-skill",
  "digest": "sha256:…",
  "manifest_present": false,
  "snapshot_at": "2026-12-08T12:00:00Z",
  "lifecycle": "snapshotted",
  "audit": { "status": "not_audited", "scanner_version": null, "ruleset_version": null,
             "findings_digest": null, "decision": null, "audited_at": null },
  "permissions_declared": {},
  "tags": []
}
```

O registro guarda **fatos** do componente (snapshot/digest, hash, `audit` status e achados,
aprovação, proveniência, `source_path`, tags). Ele **não** guarda `enabled`: essa é a
**decisão** do usuário e vive no perfil ativo (§8/§11). Um registro antigo pode ainda
carregar a chave legada `enabled`; ela é ignorada na leitura (`from_dict`) e serve só à
migração (`registry.legacy_enabled`, `gaara migrate`).

## 7. Tags

Vocabulary oficial fechado (v1): `orchestration`, `research`, `codebase`, `implementation`,
`coding`, `security`, `appsec`, `threat-modeling`, `testing`, `verification`, `quality`,
`ui-ux`, `accessibility`, `design-system`, `git`, `version-control`, `documentation`,
`automation`, `devops`, `frontend`, `backend`, `api`, `database`, `data-engineering`.

- Componente `builtin` só pode usar esse vocabulário (validado por teste).
- Componente `local` pode usar tags livres; namespace `user:<slug>` recomendado.
- Tag local nunca é promovida a oficial automaticamente.
- Recomendação = interseção entre `agent.accepted_skill_tags` e `skill.tags`;
  exibida como sugestão, nunca aplicada automaticamente.

## 8. Perfis

### 8.1 Estrutura (`~/.config/gaara/profiles/<name>.yaml`)

```yaml
schema_version: 1
profile:
  name: default
  description: null
  category: null            # slug opcional (ex. essential, development)
  host: opencode            # [OPEN] múltiplos hosts por perfil
agents:
  builtin/orchestrator: { enabled: true }
skills:
  builtin/gaara-security: { enabled: true }
assignments:
  builtin/security:
    skills: [builtin/gaara-security]
models:
  builtin/orchestrator: provider-a/model-lite
```

- Só referenciar componentes instalados; ausente ⇒ erro de validação (não é "aviso que
  finge existir").
- `enabled: true` num componente não auditado/aprovado ⇒ erro `approval_required`.
- O perfil é a **fonte única de `enabled`** (estado desejado). `agent|skill enable|disable`
  gravam o perfil global **ativo** (`profiles.save_global`, escrita atômica sob lock de
  perfil), **não** o store; `install`/`list`/`validate`/`doctor` derivam `enabled` do
  perfil efetivo (∩ registros com snapshot + aprovados).
- `models` (opcional): mapa `{component_id: "provider/model"}` que **sobrepõe**, no
  momento do `gaara install`, a precedência de modelo do componente. Chave casa o id do
  componente (`builtin/*` ou `local/*`); valor casa `provider/model`. Precedência de
  modelo: **override por agente (`agent model set` → `models:`) > default do host**. O
  pacote embutido **não declara** `model:`, então na ausência de override vale o default
  do host; `agent model reset` remove o override. Diferente de `policy`, modelo é
  **preferência, não segurança**: um perfil de projeto confiado pode sobrepor qualquer
  chave. Como o override só é aplicado na instalação, trocar um modelo exige apenas
  `gaara install` — nenhum novo snapshot, nenhum digest alterado.
- `profile.category` (opcional, slug validado, mesmo padrão de `agent.yaml`): grupo de
  apresentação do perfil exibido por `gaara team list`/`team show` e preservado por
  `gaara team save`. O schema continua `extra="forbid"`.
- Perfis de projeto: `.gaara/profile.yaml`, mesmos campos, escopo restrito ao projeto.
- `gaara migrate [--yes] [--profile NAME]`: importa o `enabled` **legado** do store para
  o perfil ativo (dry-run por padrão, backup do arquivo de perfil antes de gravar,
  idempotente — remove a chave legada do store).
- `gaara profile refresh <NAME> [--yes]`: copia o perfil do pacote embutido
  (`<GAARA_PACKAGES_HOME>/profiles/<NAME>.yaml`) sobre o do usuário, com backup
  (dry-run por padrão). Perfis embutidos **não** são copiados no `install`.

### 8.2 Precedência (não-segurança)

```
defaults do pacote → perfil global ativo → .gaara/ (projeto confiado) → overrides da CLI
```

O nível `overrides da CLI` é um override transitório em memória — ex.: o `enable` passando
`overrides={"agents": {<id>: True}}` — distinto de `--profile`, que seleciona o perfil global ativo.

Determinística e testada. Configuração de projeto pode **acrescentar** escopo de projeto,
nunca remover componentes ativos globalmente sem declaração explícita (`[OPEN]` semântica
de "remover" por projeto).

### 8.3 Precedência (segurança) — monotônica

Para cada chave de política, o valor efetivo é o **mais restritivo** entre global e
projeto. Projeto pode: ativar `strict`, reduzir limites, adicionar `deny`, exigir
confirmação extra. Projeto **não** pode: desativar scanner, reduzir severidade, aprovar
componente, ampliar limites/permissões, alterar registro de confiança.

Implementação: `Policy.merge(global, project)` compara por ranking
`deny > ask > allow` e por `min` de limites; qualquer tentativa de relaxar gera
`policy_relaxation_attempt` no relatório (não é erro fatal — a política mais restritiva
vence — mas é ruído auditável).

## 9. Lockfile (`gaara.lock`, JSON, por projeto)

```json
{
  "schema_version": 1,
  "profile": "default",
  "components": [
    { "id": "builtin/explorer", "kind": "agent", "version": null,
      "origin": "builtin", "provenance": "user_authored",
      "digest": "sha256:…", "audit": { "status": "audited_no_findings",
      "scanner_version": "0.1.0", "ruleset_version": "1" } }
  ],
  "assignments": { "builtin/explorer": ["builtin/codebase-research"] },
  "host": { "adapter": "opencode", "adapter_version": "0.1.0", "host_version": "2.2.0" }
}
```

Canônico: chaves ordenadas, indent 2, LF final, UTF-8, sem floats. Sem timestamp: duas
execuções idênticas geram bytes idênticos. `doctor` compara o lockfile com o estado real
e com o store.

## 10. Inventário do host

`~/.local/state/gaara/host/opencode/inventory.json`

```json
{
  "schema_version": 1,
  "adapter_version": "0.1.0",
  "generation_id": "uuid",
  "generated_at": "…",
  "entries": [
    { "path": "/home/u/.config/opencode/agents/gaara-orchestrator.md",
      "kind": "agent", "component_id": "builtin/orchestrator",
      "host_id": "gaara-orchestrator", "content_sha256": "…",
      "source_digest": "sha256:…", "profile": "default" }
  ]
}
```

- Agentes gerenciados contêm um marcador como **comentário YAML** na primeira linha do
  frontmatter (`# gaara:managed component=<id> source=<digest>`), para identificação mesmo
  se o inventário for perdido. Um comentário HTML (`<!-- … -->`) **antes** do `---` quebra
  o parser do OpenCode v2.2.0 — verificado com `opencode debug agents` (o frontmatter é
  ignorado e as permissões vazam para o corpo); por isso o marcador vive dentro do
  frontmatter.
- Skills **não** podem levar marcador: o frontmatter YAML precisa começar no primeiro
  byte de `SKILL.md`. Para elas, o inventário é a autoridade, e o `uninstall`/`doctor`
  confirmam por hash de conteúdo em vez de confiar só no registro.
- `content_sha256` é do **arquivo gerado**, não do snapshot — permite detectar edição
  manual e é o que o `uninstall` usa.
- Multi-geração: manter apenas a última; gerações antigas viram entradas órfãs detectadas
  pelo `doctor`.

## 11. Estados

| Estado do plano (§6.4) | `lifecycle` | `audit.status` | `enabled` |
|---|---|---|---|
| `discovered` | `discovered` | `not_audited` | `false` |
| `snapshotted` | `snapshotted` | `not_audited` | `false` |
| `not_audited` | `snapshotted` | `not_audited` | `false` |
| `audited_no_findings` | `snapshotted` | `audited_no_findings` | conforme perfil |
| `audited_with_findings` | `snapshotted` | `audited_with_findings` | `false` até decisão |
| `approval_required` | `snapshotted` | `approval_required` | `false` |
| `approved_by_user` | `snapshotted` | `approved_by_user` | `true` |
| `approval_carried_forward` | `snapshotted` | `approval_carried_forward` | `true` |
| `blocked` | `snapshotted` | `blocked` | `false` |
| `modified_since_audit` | `snapshotted` | `modified_since_audit` | `false` |

A coluna `enabled` é o **estado desejado**, derivado do **perfil efetivo** (§8) — não do
store. O store guarda apenas os **fatos** (`lifecycle`, `audit.status`/achados, `digest`,
aprovação); `install`/`list`/`validate`/`doctor` calculam `enabled` a partir do perfil
(∩ registros com snapshot + aprovados). Sem estado desejado no perfil, `enabled` é `false`.

Transições proibidas: `blocked → aprovação` sem novo snapshot; `disabled → enabled`
com `audit.status ∈ {not_audited, approval_required, blocked, modified_since_audit}`.

## 12. Escrita atômica e locks

- Lock global: `~/.local/state/gaara/locks/state.lock` via `fcntl.flock(LOCK_EX)`,
  timeout default 10 s, `LOCK_NB` em laço com backoff.
- Ordem única de aquisição: `trust → state → profile → lockfile → host`. Nunca inverter.
- Escrita: `tempfile.mkstemp` no mesmo diretório → `write` → `flush` → `os.fsync` →
  `os.replace` → `fsync` do diretório pai.
- Arquivos de estado guardam `schema_version`; migração explícita ou erro.

## 13. Gate de confiança de projeto

Registro: `~/.local/state/gaara/trust.json`

```json
{
  "schema_version": 1,
  "projects": [
    { "path": "/home/u/repo", "identity": "sha256:…",
      "trusted_at": "…", "trusted_by": "user", "profile_snapshot": "…" }
  ]
}
```

- `identity = sha256("gaara-project-v1\0" + canonical_path + "\0" + normalized_git_remote)`
  onde `normalized_git_remote` é `""` se ausente. `canonical_path = os.path.realpath`.
- Antes do trust: detectar **apenas** a existência de `.gaara/` (via `lstat`, sem
  enumerar). Se `.gaara` for symlink ou resolver fora da raiz ⇒ rejeitar e reportar.
- Depois do trust: enumerar somente `.gaara/skills/*`, `.gaara/agents/*`,
  `.gaara/profile.yaml`, `.gaara/gaara.yaml`.
- Identidade divergente ⇒ tratar como **não confiável** e exigir novo `project trust`.
- `untrust` remove a entrada; gerações futuras no host não incluem o projeto, mas
  artefatos já instalados só saem com `uninstall`/`install` (o `doctor` aponta o drift).
- Nenhum hook, script de instalação ou instrução contida no repositório pode chamar
  `project trust`. A CLI exige TTY interativo e confirmação digitada (`[OPEN]` texto exato
  da confirmação; sugestão: digitar o caminho canônico).

## 14. Contrato de agente para o host (OpenCode v2)

Gerado a partir do snapshot aprovado:

```markdown
---
# gaara:managed component=builtin/orchestrator source=sha256:…
description: "<descrição do manifesto, escalar YAML entre aspas>"   # neutraliza newlines/`---`
mode: primary            # orchestrator; subagent para os demais
permissions:
  - action: skill
    resource: "*"
    effect: deny
  - action: skill
    resource: "gaara-security"
    effect: allow
---
<corpo de PROMPT.md, verbatim>
```

O marcador é um **comentário YAML** logo após o `---` de abertura: identificável e fora
do corpo/system prompt. Um `<!-- -->` antes do frontmatter é rejeitado pelo host (§10,
verificado com `opencode debug agents`). `description` vai entre aspas (JSON-encoded)
para que `---`/newline no texto não feche o frontmatter (§10, F-P5-1).

- O corpo do prompt **não** é reescrito (hash do snapshot continua válido para auditoria;
  o hash do artefato gerado é diferente e fica no inventário).
- Permissões declaradas: o adaptador traduz cada ação de `agent.yaml.permissions` em
  regras do host, mantendo o efeito declarado — `read`→`read`, `write`→`edit`,
  `shell`→`shell`, `subagent`→`subagent`, `network`→`webfetch`+`websearch`. `mcp` não tem
  ação equivalente no host ⇒ **no-op** documentado (nenhuma regra emitida; vale o default
  do host). Ação não declarada também não emite regra. Ordem de emissão fixa
  (`read, edit, shell, subagent, webfetch, websearch`; o bloco `skill` vai por último).
- Permissões com escopo por padrão: OpenCode v2.6.6 suporta regras `resource` glob
  (última regra que casa vence; verificado com `opencode debug agents --standalone`).
  O adaptador emite regras com escopo logo após a regra curinga da ação:
  `builtin/tester` → `edit` allow em `tests/*` e `*/tests/*` (curinga `edit` vira deny);
  `builtin/docs-writer` → `edit` allow em `docs/*` e `*/docs/*` (curinga `edit` vira
  deny); `builtin/git-manager` → `shell` allow em `git status*` e `git diff*`, ask em
  `git commit*`, deny em `git push*` e `*--force*`. Agentes read-only (`explorer`,
  `architect`, `reviewer`, `security`, `debugger`, `designer`) não têm allow de
  write/edit e usam `shell: ask`; `researcher` mantém `shell: deny`.
- Enforcement é do **host**, não do GAARA: o v2 honra `permissions` (§17); o v1
  (`opencode-ai`, major `< 2`) as ignora, então as mesmas regras viram apenas prompt.
  O campo legado `tools:` é descartado pelo host v2.2.0 (a rede trafega por
  `permissions:`).
- Nenhuma permissão `deny` para `read`/`edit` é inventada pelo adaptador além do
  estreitamento de `edit` dos agentes com escopo (`tester`, `docs-writer`): o usuário
  decide o perfil; o adaptador só nega skills não atribuídas.

## 15. `[OPEN]` — decisões que a Fase 0C/1 deve fechar

1. Texto/forma da confirmação de `project trust`.
2. `extra_skill_allow` no perfil (deixar agentes GAARA verem skills pessoais do usuário).
3. Sombreamento de skill de projeto sobre global (§2.2).
4. `host` por perfil vs. um host ativo global.
5. Versão do schema do lockfile se o adapter precisar registrar mais campos.

## 16. Provisionamento `init --starter`

`gaara init --starter` provisiona o pacote inicial em um comando (idempotente):

1. cria o layout de diretórios e o perfil `default` (§8) — o mesmo que `init` sem flag;
2. copia o perfil embutido `basic-team` (`INITIAL_PROFILE`) para
   `<config>/profiles/basic-team.yaml` (backup + escrita atômica sob lock) e o torna o
   perfil **ativo**;
3. habilita cada componente do perfil `basic-team` (5 agentes + 5 skills `g-*` = 10
   componentes); o trust só auto-aprova `builtin/*`
   (`yes = component_id.startswith("builtin/")`), então um `local/*` presente no perfil
   pediria aprovação;
4. materializa o perfil efetivo no host (`install`) e reporta
   `activated basic-team: 5 agents + 5 skills in profile, 10 files installed`.

O perfil embutido `starter` (10 agentes + 10 skills, sem `category`) é legado/deprecado:
permanece no pacote para instalações antigas e `gaara profile refresh starter`, fica
oculto em `gaara team list` por padrão (visível só com `--all`, texto e `--json`), e o
aviso de drift do perfil embutido no `doctor` só aparece quando `starter` é o perfil
ativo; perfis `starter` já existentes não são tocados. No `basic-team`, `gaara validate`
imprime 7 avisos não-fatais
`delegates_to_disabled` (o orchestrator declara 11 delegados, 4 habilitados no perfil) e
sai 0; `gaara doctor` reporta `problemas: 0`.

Idempotente: reexecutar mantém um perfil idêntico (diferenças são salvas em backup e
substituídas), não re-snapshot um digest já registrado e a aplicação no host vira `noop`.
`gaara init` sem a flag cria apenas diretórios + `default` vazio (nenhum componente).

## 17. Sonda da linha do host (v1 × v2)

`install` e `doctor` probam o binário do host (`GAARA_OPENCODE_BIN`, default `opencode`)
executando `opencode --version` (`src/gaara/hostprobe.py`):

- major `≥ 2` ⇒ linha **v2** (`@opencode/cli`); major `< 2` ⇒ **v1** (`opencode-ai`);
- versão ausente, timeout ou erro ⇒ `unknown`. A sonda **nunca** levanta erro.
- A linha decide se `permissions` são honradas (§14): v2 honra, v1 ignora.

Host não-v2 (v1 ou `unknown`) ⇒ aviso amarelo `host: …`. `--require-v2` em
`install`/`doctor` converte o aviso em falha fechada (exit 2). Em `doctor` a sonda é
apenas informativa — nunca conta em `problemas`.

## 18. Baseline de auditoria (só achados novos)

`packages/builtin-security-baseline.json` fixa, por componente builtin, o conjunto
normalizado de achados do snapshot a partir do qual foi gerado (o **digest** fica só
como metadado informativo). `audit` e `enable` suprimem os achados **conhecidos** keyed
pelo **conjunto de achados** (não pelo digest): um achado que não está no conjunto é
**novo**. Como o conjunto não depende do bit de execução (POSIX-only), a supressão vale
igual em todo SO.

Só os achados **novos** decidem: todos conhecidos ⇒ `audited_with_findings` (ativável,
sem aprovação); qualquer novo ⇒ `approval_required`; scan vazio ⇒ `audited_no_findings`.
`audit` imprime `baseline: K known, N new`. `builtin/g-security` = 202 conhecidos / 0
novos ⇒ instalado por `init --starter` sem aprovação. Regenerar (determinístico):

```bash
GAARA_PACKAGES_HOME=packages .venv/bin/python tools/gen_builtin_baseline.py
```

Um teste (`tests/integration/test_audit_baseline.py`) falha quando o conjunto de achados
diverge do pack (exec-bit-insensitive).

## 19. CLI — JSON de listagem e comandos de equipe

### 19.1 `gaara list --json`

Emite um array ordenado por `id`; cada entrada tem:

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | string | ex. `builtin/orchestrator` |
| `kind` | string | `agent` ou `skill` |
| `scope` | string | `global` ou `project` |
| `lifecycle` | string | `snapshotted` (ou `discovered`) |
| `audit` | string | status de auditoria |
| `enabled` | bool | do perfil efetivo ativo |
| `category` | string \| null | categoria do agente (fallback `community`); `null` para skills |
| `delegates_to` | string[] | alvos de `routing.delegates_to` do agente (ordenados; `[]` para skills/sem routing) |

### 19.2 `gaara team list|show|apply|save|use`

- `gaara team list [--all] [--json]` — lista os presets embutidos atuais em
  `packages/profiles/` (`basic-team`, `development-team`, `full-stack-team`,
  `security-audit-team`). O legado/deprecado `starter` fica oculto por padrão e aparece só
  com `--all` (tabela texto e JSON). Tabela texto: `name | category | description`, `*` no
  perfil inicial (`basic-team`, o que `gaara init --starter` provisiona) e, com `--all`,
  `(legado)` no `starter`. JSON: `name`, `description`, `category` (nullable), `agents`,
  `skills`, `count` (agentes habilitados) e `legacy: true` apenas no `starter` quando
  `--all` é passado.
- `gaara team show <preset>` — categoria, descrição, agentes (com categoria e skills
  atribuídas), skills e atribuições do preset.
- `gaara team apply <preset> --name <novo> [--dry-run] [--yes]` — copia o preset para um
  novo perfil global (`<config>/profiles/<novo>.yaml`), sem ativá-lo. Recusa sobrescrever
  perfil existente (rc 5); valida o nome e os componentes referenciados.
- `gaara team save <nome> [--description TEXT]` (`-d`) — copia o perfil **ativo** para um
  novo perfil global, preservando `category`, agentes, skills, atribuições, política e
  `models`; sem `--description` mantém a descrição de origem. Nunca sobrescreve (colisão
  case-insensitive, rc 5); nome inválido rc 2; não ativa o novo perfil (`gaara profile use
  <nome>` em seguida).
- `gaara team use <preset>` — aplica o preset embutido em um perfil global nomeado como o
  preset (sem sobrescrever um perfil existente: mantém personalizações), valida componentes
  desconhecidos (rc 2) e nome inválido (rc 2), e ativa o perfil (`created <nome> from
  <preset>: N agents/M skills`; apenas `active profile: <nome>` quando já existia). Não
  roda `gaara install` (separado via plugin).

Equipes adiadas: `data-engineering-team` e `devops-platform-team` não são embarcadas —
dependem dos agentes DevOps e Data Engineer, que ainda não existem; §4 proíbe referenciar
agente inexistente em perfil instalável.
