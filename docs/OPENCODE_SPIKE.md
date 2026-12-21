# OPENCODE_SPIKE — Fase 0A

> Status: **parcialmente concluído** (validação de configuração e descoberta feitas; execução real com modelo pendente, ver §7)
> Data: 2026-12-08
> Versão do host: **OpenCode v2.2.0** (`/home/matheus/.opencode/bin/opencode`)
> Ambiente: **Ubuntu 24.04.5 LTS (Noble), x86_64**, kernel Linux

Este documento registra evidências do spike exigido pela §9.1 / Fase 0A do plano.
Nada aqui foi inferido de memória ou de exemplos de terceiros: cada afirmação aponta
o comando e a saída que a sustenta, ou está marcada explicitamente como documentação
oficial do host.

---

## 1. Versão e caminhos

```
$ opencode --version
opencode v2.2.0

$ opencode debug paths
home       /home/matheus
data       /home/matheus/.local/share/opencode
cache      /home/matheus/.cache/opencode
config     /home/matheus/.config/opencode
state      /home/matheus/.local/state/opencode
tmp        /tmp/opencode
bin        /home/matheus/.cache/opencode/bin
log        /home/matheus/.local/share/opencode/log
repos      /home/matheus/.local/share/opencode/repos
db         /home/matheus/.local/share/opencode/opencode.db
```

Consequências para o adaptador:

- O host **não** usa XDG puro: `config` é fixo em `~/.config/opencode` e `data` em
  `~/.local/share/opencode`. O adaptador deve resolver esses caminhos do host, não
  assumir `$XDG_*`. Onde o host expõe um comando (`debug paths`), o adaptador pode
  consultá-lo; caso contrário, espelhar a regra conhecida desta versão.
- Existe um banco (`opencode.db`) e um diretório `repos/`. O GAARA **não deve**
  escrever neles; são estado interno do host.

> **Nota V1×V2 (2026-12-15):** `opencode --version` → `v2.2.0` identifica a linha **V2**
> (`@opencode/cli`). A linha **V1** (`opencode-ai`, major `< 2`) **ignora `permissions`
> silenciosamente** → bash/edição/rede ficam liberados apesar do perfil. `install`/`doctor`
> sondam o binário (`GAARA_OPENCODE_BIN`, default `opencode`) e avisam; `--require-v2` falha
> fechado (exit 2). Sonda best-effort: sem binário = `unknown`, nunca exceção.

## 2. Descoberta e precedência de configuração

`opencode debug config` lista as fontes ativas, em ordem. No diretório de teste
(`/tmp/opencode/gaara-spike`, com `opencode.jsonc` e `.opencode/`):

```
sources: [
  "/home/matheus/.config/opencode/opencode.json",
  "/home/matheus/.config/opencode",
  "/tmp/opencode/gaara-spike/opencode.jsonc",
  "/tmp/opencode/gaara-spike/.opencode"
]
```

- Configuração global: `~/.config/opencode/opencode.json` (e o diretório de config).
- Configuração de projeto: `opencode.jsonc` + diretório `.opencode/` na raiz do projeto.
- Documentação oficial (v2): a descoberta de projeto caminha do diretório atual até a
  raiz do filesystem, incluindo cada nível.

**Decisão de adaptador (ver §6):** o GAARA não edita `opencode.json` do usuário.
Tudo o que ele instala vive em arquivos próprios (`agents/*.md` e `skills/<id>/SKILL.md`),
que o host descobre por convenção e que podem ser removidos individualmente.

## 3. Skills — formato, IDs e fontes

Fonte: documentação oficial da versão (`https://opencode.ai/docs/skills/`) confirmada
contra o comportamento local.

### 3.1 Forma de arquivo

Dois formatos aceitos em cada raiz de skills:

```
skills/
├── review.md                 → ID "review"        (markdown plano, só na raiz da fonte)
└── git-release/
    └── SKILL.md              → ID "git-release"   (diretório = 1 skill)
```

- Um diretório que contenha `SKILL.md` é **uma** skill; o host não procura skills
  aninhadas dentro dela.
- O ID vem do **caminho**, não do frontmatter (`name` é apenas rótulo de exibição).
- IDs são case-sensitive; a convenção recomendada é kebab-case `^[a-z0-9]+(-[a-z0-9]+)*$`
  (a v2 não impõe esse padrão em runtime).
- Profundidade máxima de busca: 6 diretórios abaixo da raiz da fonte.
- Arquivos/diretórios ocultos e `node_modules` são ignorados.

### 3.2 Frontmatter relevante

| Campo | Efeito |
|---|---|
| `name` | rótulo de exibição |
| `description` | resumo mostrado ao modelo; **sem description a skill não é anunciada** |
| `metadata.opencode/autoinvoke: false` | oculta a skill da lista do modelo (continua carregável por ID) |
| `disable-model-invocation: true` | equivalente ao acima (o `opencode/autoinvoke` vence se ambos existirem) |
| `license`, `compatibility` | aceitos e **não interpretados** pela v2 |

O corpo Markdown (sem frontmatter) é anexado à conversa quando a skill é carregada;
o host também entrega o diretório-base e uma amostra de até 10 caminhos de arquivos
de apoio. Conteúdo de arquivos de apoio **não** é carregado automaticamente.

### 3.3 Raízes de descoberta

| Escopo | Caminhos |
|---|---|
| Global | `~/.config/opencode/skills` |
| Compat. global | `~/.claude/skills`, `~/.agents/skills` |
| Projeto | `.opencode/skills` |
| Compat. projeto | `.claude/skills`, `.agents/skills` |

Além disso, a chave de configuração `skills` aceita raízes adicionais:

```jsonc
{ "skills": ["./team-skills", "~/shared/opencode-skills", "/opt/company-skills", "https://…/skills/"] }
```

- Caminho relativo resolve a partir do **diretório de trabalho** do host, não do arquivo
  de configuração → o adaptador deve usar **caminho absoluto**.
- Arrays `skills` de fontes diferentes são **concatenados**, nunca substituídos.
- URL HTTP carrega um catálogo `index.json` (fora do escopo do MVP).

### 3.4 Precedência (menor → maior)

```
1. built-ins
2. .claude/skills   (global, depois do ancestral mais distante ao mais próximo)
3. .agents/skills   (idem)
4. ~/.config/opencode/skills
5. .opencode/skills do projeto
6. entradas explícitas de `skills` na configuração (ordem de prioridade do config e do array)
```

Skills são selecionadas **por ID**: a fonte posterior substitui a anterior com o mesmo ID.
Isso é relevante para o GAARA: um ID prefixado evita sobrescrever skills de terceiros.

**Verificação local:** o `opencode.jsonc` do projeto de teste declarou
`"skills": ["/tmp/opencode/gaara-store/sha256/abc123"]` e `opencode debug config`
resolveu a chave exatamente para esse caminho absoluto. A raiz externa foi aceita como
fonte (nenhum erro de validação de config).

## 4. Agentes — formato, IDs e permissões

### 4.1 Locais

```
~/.config/opencode/agents/<name>.md      (global)
.opencode/agents/<name>.md               (projeto)
```

- ID derivado do caminho; `team/reviewer.md` → ID `team/reviewer`.
- Frontmatter aceita `name` (string, sobrescreve o ID derivado), `description`, `mode`,
  `model`, `permissions`, `steps`, `hidden`, `color`, `disabled`, `request`.
- O corpo Markdown é o **system prompt** do agente.
- `mode`: `primary` (padrão de agente custom), `subagent`, `all`.
- Também é possível declarar agentes em JSONC sob `agents.<id>`; as duas formas se
  fundem quando o ID coincide (`agents.<id>` exige `name` igual no frontmatter, ou
  omitir `name`).

### 4.2 Permissões

`permissions` é uma **lista ordenada** de regras; a **última regra que casa vence**.
Campos: `action` (com wildcards), `resource` (com wildcards), `effect` (`allow` | `ask` | `deny`).
Regras globais são aplicadas **antes** das regras por agente, portanto regras do agente
podem refinar/negar o global.

Ações relevantes: `shell`, `edit`, `subagent`, `read`, `glob`, `grep`, `webfetch`,
`websearch`, **`skill`**.

O GAARA sempre emite uma regra `edit` por agente: a partir de `permissions.write` quando
declarada, senão derivada da capability `write` (`write` presente → `allow`, ausente →
`deny`), para nunca depender do `edit: allow` implícito do host. `edit: deny` + `shell: ask`
não é read-only absoluto (shell aprovado escreve via `>`); read-only duro exige `shell: deny`.

`agent` × `subagent`: o pai controla quem pode lançar via `action: subagent`;
o filho usa as próprias permissões.

### 4.3 Evidência local de parsing

Agente criado em `.opencode/agents/spike-agent.md` com:

```yaml
---
description: GAARA spike agent with skill scoping
mode: primary
permissions:
  - action: skill
    resource: "*"
    effect: deny
  - action: skill
    resource: "spike-skill-a"
    effect: allow
---
```

`opencode debug agents` retornou o agente com `system` = corpo do Markdown,
`description` correta e a lista de permissões na ordem esperada:

```
{"action": "*",             "resource": "*",           "effect": "allow"}   # global implícito
{"action": "skill",         "resource": "*",           "effect": "deny"}    # agente
{"action": "skill",         "resource": "spike-skill-a","effect": "allow"}  # agente
{"action": "browser",       "resource": "*",           "effect": "deny"}    # global
```

O agente declarado em JSONC (`spike-json-agent`, `mode: subagent`) também foi carregado
com suas regras de skill, confirmando que frontmatter YAML e JSONC produzem o mesmo
resultado de permissões.

### 4.4 Delegação efetiva via regras `subagent` (observação empírica, Fase 5)

> **Nota (2026-12-21):** o OpenCode v2.2.0 **preserva** `action: subagent` com regras por
> recurso. O orchestrator materializado pelo GAARA emite
> `{action: subagent, resource: "*", effect: deny}` seguido de uma regra `allow` por host id
> de cada delegado efetivo (`routing.delegates_to` ∩ habilitados ∩ materializados). A
> ordem fixa e a semântica "última regra que casa vence" (§4.2) foram confirmadas com
> `opencode debug agents` no contrato de geração.
>
> **Limite:** a invocação **runtime** de subagentes (o pai lançando um delegado e o host
> respeitando a negação) **não** foi exercitada ponta-a-ponta neste ambiente — não havia
> credencial de modelo utilizável para uma sessão real. A preservação/parse das regras foi
> verificada; o enforcement efetivo em sessão continua pendente (ver §7).

## 5. Escopo de skills por agente — resultado do spike

### Classificação: `native_per_agent` (verificado em configuração; runtime pendente)

O host expõe `action: skill` com `resource` = ID da skill, por agente, com efeito
`deny` que **oculta a skill da lista do modelo e rejeita o carregamento**. Isso é
mecanismo nativo de escopo — não é necessário reescrever prompts nem usar
`prompt_referenced`.

> **Regra de frontmatter (GAARA).** O host deriva o ID da skill do **caminho** (§3.1)
> e o `resource` gerado por agente é esse ID — o **nome do diretório** instalado. O
> `name` do frontmatter é só rótulo de exibição; mesmo assim o GAARA exige que ele
> **seja igual ao slug do diretório** (e que o YAML seja válido e traga `description`),
> para o rótulo não divergir do ID autorizado. `skill add`/`skill enable` avisam quando
> não casa; `skill add --apply` aborta (`EXIT_USAGE`) e recusa importar/habilitar.

Sequência carregada por skill (documentação oficial):

1. seleciona a definição atual do ID;
2. **checa a permissão `skill` do agente selecionado**;
3. anexa o corpo sem frontmatter + diretório-base + amostra de arquivos.

### Limitação crítica que **não** pode ser mascarada

`deny` em `skill` controla o **tool de skill**, não o acesso a arquivos. Se um agente
tem `read` amplo, ele ainda pode ler `~/.config/opencode/skills/<outra>/SKILL.md` como
texto comum. Portanto:

> Isolamento de skill por agente no OpenCode = **controle de exposição/atenção e de
> carregamento estruturado**, não confidencialidade. O GAARA deve declarar isso em
> `install`, `doctor` e na documentação; nunca apresentar `assign` como sandbox.

Mitigação opcional a avaliar depois: instalar skills fora de caminhos legíveis por
agentes restritos (exigiria política de `read` sobre `~/.local/share/gaara`), o que
é frágil e não deve ser prometido no MVP.

## 6. Decisões de integração propostas

### 6.1 Instalar por cópia em diretórios do host (Opção A — adotada)

O adaptador materializa, a partir de snapshots aprovados no store:

| Artefato GAARA | Destino no host (global) | Destino (projeto, se o usuário pedir) |
|---|---|---|
| skill `builtin/gaara-security` | `~/.config/opencode/skills/gaara-security/SKILL.md` | `.opencode/skills/gaara-security/SKILL.md` |
| agente `builtin/orchestrator` | `~/.config/opencode/agents/gaara-orchestrator.md` | `.opencode/agents/gaara-orchestrator.md` |

- Agentes recebem prefixo `gaara-` (evita colisão com agentes do usuário/plugins e
  torna o ID reversível e reconhecível).
- Skills **não** recebem prefixo `gaara-` por padrão (evita IDs feios como
  `gaara-gaara-security`); o inventário registra o mapeamento ID lógico → ID do host.
  Se o ID do host já existe e **não** é gerenciado pelo GAARA, o install falha fechado
  e pede decisão do usuário (não sobrescreve).
- Nada é escrito no `opencode.json` do usuário.

### 6.2 Opção B (avaliada, não adotada no MVP)

Apontar `skills: ["/home/…/.local/share/gaara/skills"]` para o store e não copiar.
Vantagem: uma cópia só. Desvantagens: exige editar a configuração do usuário (bloco
gerenciado em JSONC, merge frágil, sem comentários confiáveis), e um caminho relativo
mal resolvido quebra silenciosamente. Fica registrado como alternativa se o número de
skills crescer muito.

### 6.3 Mapeamento de IDs

Regra determinística (a ser validada por teste):

```
agent  builtin/orchestrator      → gaara-orchestrator
agent  local/<slug>              → gaara-local-<slug>
skill  builtin/gaara-security    → gaara-security
skill  local/<slug>              → <slug>        (se livre) | gaara-local-<slug> (se colidir)
```

O mapeamento vive no inventário de arquivos gerenciados (§9.3 do plano) e no lockfile.

### 6.4 Permissões geradas por agente

Cada agente gerenciado recebe regras explícitas, nesta ordem:

```yaml
permissions:
  - action: skill
    resource: "*"
    effect: deny
  - action: skill
    resource: "<skill-id-1>"
    effect: allow
  # … uma regra allow por skill atribuída no perfil
```

Consequência: skills atribuídas pelo GAARA ficam disponíveis **só** para os agentes
que as receberam no perfil. Skills fora do GAARA (do usuário) também ficam ocultas
desses agentes — efeito colateral a documentar no `doctor`. Se o usuário quiser que
um agente GAARA veja suas skills pessoais, o adaptador deve emitir um `allow` para o ID
correspondente (campo `extra_skill_allow` no perfil — decisão adiada, ver §8).

## 7. O que ainda não foi provado (pendências para 0C)

O ambiente não tem credencial de modelo utilizável (`DEEPSEEK_API_KEY` ausente e o
endpoint local `127.0.0.1:20128` não respondeu), então **não** foi feita execução real
de agente.

A implementação do 0C (store/hash/scanner/CLI/artefato) está pronta e coberta por teste;
o que falta é apenas a prova com modelo real:

1. Uma sessão real descobre a skill instalada e a carrega por `@skill-id`.
2. Um agente com `skill: *` + `deny` para o ID **não** carrega a skill negada
   (prova de enforcement em runtime, não só de parsing de config).
3. Um agente com `allow` explícito carrega a skill e recebe o diretório-base correto.
4. Um `SKILL.md` com arquivos de apoio entrega a amostra de caminhos esperada.
5. `read` de outro `SKILL.md` por agente negado se comporta como descrito em §5.
6. Um agente `subagent` é lançado pelo orchestrator e a regra `subagent` `deny`/`allow` é
   honrada em sessão real (enforcement runtime das regras da §4.4).
   (prova da limitação, para documentar honestamente).

Para repetir a prova quando houver credencial: rode o smoke test de
`docs/ROADMAP.md` (Fase 0C), aponte `GAARA_OPENCODE_CONFIG_HOME` para o config real do
host e abra uma sessão com o agente que tem `allow` para o ID instalado.

## 8. Perguntas abertas (não bloqueiam 0B)

1. `hidden: true` em agentes GAARA: agentes de trabalho (`explorer`, `implementer`, …)
   devem aparecer como subagents lançáveis; o `orchestrator` deve ser `primary`.
   Decidir se o starter define `default_agent`.
2. `step`/modelo: o perfil deve poder fixar `model` por agente? O plano não pede; MVP
   herda o modelo da sessão. Registrar como `null` explícito no perfil.
3. Colisão de IDs com o plugin `oh-my-opencode-slim` ativo neste ambiente
   (ele já injeta agentes `orchestrator`, `explorer`, `fixer`, …). O install do GAARA
   não deve sobrescrever esses IDs — o prefixo `gaara-` do lado agente resolve; a
   decisão de skills (§6.3) precisa do teste de colisão.
4. Skills HTTP/catálogo: fora do MVP; mas o schema do perfil deve reservar o campo.

## 9. Inventário de evidências

| Evidência | Comando / arquivo |
|---|---|
| Versão do host | `opencode --version` → `v2.2.0` |
| Caminhos do host | `opencode debug paths` |
| Ordem das fontes de config | `opencode debug config` |
| Parsing de agente Markdown + permissões | `/tmp/opencode/gaara-spike/.opencode/agents/spike-agent.md` + `opencode debug agents` |
| Parsing de agente JSONC + `skills` array | `/tmp/opencode/gaara-spike/opencode.jsonc` + `opencode debug agents` / `debug config` |
| Docs de skills/agentes da versão | `https://opencode.ai/docs/skills/`, `https://opencode.ai/docs/agents/` |
| Descoberta de skill externa (store) | `skills: ["/tmp/opencode/gaara-store/sha256/abc123"]` resolvido no `debug config` |

Artefatos de teste ficam fora do repositório (`/tmp/opencode/gaara-spike`), porque
contêm caminhos absolutos da máquina e não são fixtures estáveis. Fixtures de contrato
versionadas serão criadas em `tests/integration/test_opencode_contract.py` na Fase 5.
