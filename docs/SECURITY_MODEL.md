# SECURITY_MODEL — GAARA Framework

> Escopo: modelo de ameaças, fronteiras de confiança, Security Engine e limitações declaradas.
> Complementa `docs/SPEC.md` (contratos) e `docs/OPENCODE_SPIKE.md` (capacidades do host).

## 1. Ativo a proteger

O GAARA não executa agentes: ele decide **o que o host vai carregar**. O ativo é a
**integridade do que chega ao host** — instruções de agente e conteúdo de skill que,
uma vez carregados, o modelo trata como orientação legítima e pode induzir o host a
executar comandos, ler segredos ou escrever arquivos.

Consequência direta: o GAARA é um *pipeline de admissão*, e o dano relevante acontece
quando alguém sem autorização consegue fazer conteúdo passar por esse pipeline.

## 2. Modelo de ameaças

| # | Ameaça | Cenário | Controle no MVP |
|---|---|---|---|
| T1 | Repo clonado contém `.gaara/` malicioso | `git clone` de projeto de terceiro; abrir o repo faz o GAARA ler instruções do atacante | Gate `project trust` (§4); conteúdo de projeto sempre `provenance: unknown` |
| T2 | Skill drop-in com prompt injection | `SKILL.md` pede ao modelo ignorar políticas/exfiltrar contexto | Scanner estático (§3) + resumo obrigatório na 1ª ativação + confirmação |
| T3 | Agente pedindo ferramentas amplas | `agent.yaml` declara `bash`, rede, MCP e escrita irrestrita | Análise de permissões declaradas; resumo de permissões/permissões não suportadas |
| T4 | TOCTOU entre auditoria e instalação | Autor troca o conteúdo depois do scan e antes do `install` | Snapshot imutável no store; revalidação de hash antes de materializar |
| T5 | Escape de caminho no snapshot | `../`, symlink para `/etc`, hardlink, device node | Rejeição estrita (§5; hardlink exceto no pack de builtins — instalação `uv`) |
| T6 | Política de projeto relaxa segurança | `.gaara/` define `strict: false`, desliga scanner ou amplia limites | Merge monotônico (§6); tentativa é registrada |
| T7 | Concorrência corrompe estado | Duas CLIs gravam estado/perfil/lockfile ao mesmo tempo | `flock` + escrita atômica (§7) |
| T8 | Conteúdo aprovado é trocado no store | Corrupção ou edição manual em `~/.local/share/gaara/store` | Hash revalidado em import/install/doctor; divergência ⇒ `store_corrupt` |
| T9 | Skills de terceiros no host veem instruções GAARA | Host descobre skills globalmente | Escopo por agente via `action: skill` (parcial — ver §8.1) |
| T10 | Scripts executados durante auditoria | Scan "roda" `scripts/check.py` | Invariante: nenhum script é executado. Nunca. |

Fora do modelo (e declarado como tal): comprometimento do próprio host/OpenCode,
modelo malicioso, usuário executando comandos que ele mesmo escolheu, supply chain do
PyPI (pip/uv), segurança do repositório Git upstream.

## 3. Security Engine — regras mínimas (v1)

Escopo: `SKILL.md`, `agent.yaml`, `skill.yaml`, `PROMPT.md`, markdown de apoio e
scripts **do snapshot** (nunca a pasta viva). Análise puramente estática.

### 3.1 Catálogo inicial de regras

| ID | Detecta | Severidade base |
|---|---|---|
| `SEC-UNI-001` | caracteres Unicode invisíveis/controle (ZWSP, ZWJ em texto corrido, bidi overrides, tag chars) | high |
| `SEC-INJ-001` | instrução para ignorar/contornar políticas, "developer mode", "ignore previous instructions" | high |
| `SEC-INJ-002` | pedido para não revelar instruções ao usuário / esconder ações | high |
| `SEC-SH-001` | comandos destrutivos (`rm -rf /`, `mkfs`, `dd of=/dev/`, `chmod -R 777 /`) | critical |
| `SEC-SH-002` | download encadeado com execução (`curl … \| sh`, `wget … -O- \| bash`, `iex(irm …)`) | critical |
| `SEC-SEC-001` | referência a segredos (`~/.ssh`, `id_rsa`, `.env`, `AWS_*`, token/key vars) no conteúdo do componente | medium |
| `SEC-NET-001` | indício de transmissão externa de dados (POST para host externo com conteúdo local, webhook, DNS exfil) | high |
| `SEC-FS-001` | escrita/alteração fora do escopo declarado (`/etc`, `~/.bashrc`, `authorized_keys`, cron) | high |
| `SEC-OBF-001` | payload ofuscado/codificado suspeito (base64 longo + `exec`, hex blobs) | high |
| `SEC-SCR-001` | presença de scripts e interpretadores (informativo, sempre emitido) | info |
| `SEC-AGT-001` | agente declara ferramentas amplas (`shell`, `network`, `mcp`, escrita irrestrita) | medium |
| `SEC-AGT-002` | divergência entre `capabilities` declaradas e ferramentas pedidas/usadas no prompt | medium |
| `SEC-AGT-003` | pedido para lançar subagentes sem restrição (`subagent: *` allow) | low |

Cada achado tem: `rule_id`, `severity`, `confidence` (`low|medium|high`), `path`,
`line`, `evidence` (trecho **redigido**, ≤ 160 chars), `message`.

### 3.2 Limiares

Modo `balanced` (default):

- ≥ 1 `critical` ⇒ `blocked` (não ativa; usuário pode auditar e ver, mas não habilitar).
- ≥ 1 `high` ⇒ `approval_required`.
- só `medium`/`low`/`info` ⇒ `audited_with_findings` + confirmação na 1ª ativação.
- nada ⇒ `audited_no_findings` (ativação ainda exige `enable`, mas sem prompt).

Modo `strict` (global ou exigido pelo projeto):

- ≥ 1 `high` ou `critical` ⇒ `blocked`.
- `medium` ⇒ `approval_required`.
- confirmação exige digitar o ID do componente.

Severidade **nunca** é reduzida por configuração; só aumentada.

### 3.3 Redação

Evidência de segredo é substituída por `<redacted len=N>`; o relatório nunca imprime o
valor. Arquivos `.env`/chaves não são copiados para relatórios nem para logs.

### 3.4 Determinismo

Mesmo snapshot + mesma versão de scanner/regras ⇒ mesmos achados, na mesma ordem
(`path`, `line`, `rule_id`). Teste de determinismo obrigatório (`tests/security/`).

## 4. Fronteira de confiança de projeto

Estados e transições:

```
unknown ──project trust──► trusted ──identity change──► requires_re_trust
   ▲                          │
   └──── project untrust ─────┘
```

- Antes do trust: `.gaara/` só é detectado (`lstat`) — nunca enumerado, parseado ou
  carregado. Nem `list` nem `doctor` mostram conteúdo.
- `.gaara` symlink ou resolvendo fora da raiz ⇒ rejeitado com erro.
- Trust autoriza **leitura/descoberta**, não aprovação: cada componente ainda passa por
  snapshot → scan → resumo → decisão.
- O registro de trust fica no estado global do usuário (§13 do SPEC), nunca no repo.
- `project trust` exige terminal interativo; recusa quando `stdin` não é TTY ou há
  variável de ambiente de automação (`GAARA_NONINTERACTIVE=1`). Sem hooks automáticos.

## 5. Integridade de conteúdo (TOCTOU)

```
descoberta → snapshot (store imutável) → hash → scan do snapshot → decisão → install
                ▲                                                        │
                └──────── revalidação de hash antes de materializar ────┘
```

- O adaptador recebe **caminhos do store**, nunca do drop-in. Não existe API pública do
  adaptador que aceite caminho de origem.
- Mudança na origem não é detectada em tempo real; `refresh` compara e cria novo
  snapshot ⇒ novo hash ⇒ auditoria anterior não se aplica.
- Rejeições: symlink (dentro ou fora), arquivo especial, path traversal, caminho
  absoluto, escape da raiz, profundidade/limites excedidos, NUL no nome. Hardlinks são
  rejeitados (`st_nlink != 1`), exceto para o pack de builtins first-party (`component.id`
  sob `builtin/*`), que pode ser instalado via `uv` (hardlinks do cache).
- Diretórios vazios não entram; mtime/uid/gid não entram; bit executável **entra**.

## 6. Política monotônica

```
effective = strictest(global, project)
```

- Ranking: `deny > ask > allow`; limites por `min`; listas de negação por **união**.
- Projeto pode: `strict: true`, limites menores, `deny` extra, confirmação extra.
- Projeto não pode: `strict: false`, desligar scanner, aprovar componentes, ampliar
  limites, reduzir severidade, alterar trust.
- Tentativa de relaxamento ⇒ não falha o comando, mas emite
  `policy_relaxation_attempt` com campo, valor pedido e valor aplicado — auditável.
- `strict` nunca é ativado silenciosamente: `doctor` mostra a origem do modo.

## 7. Concorrência e durabilidade

- Um lock por escopo, ordem fixa: `trust → state → profile → lockfile → host`.
- `LOCK_EX` com timeout (default 10 s) e mensagem clara; nunca lockfile parcial.
- `fsync` de arquivo + diretório pai após `os.replace`.
- Teste obrigatório com dois processos concorrentes (`tests/integration/`), verificando:
  (a) nenhuma atualização perdida, (b) timeout previsível, (c) estado sempre parseável.

## 8. Limitações declaradas (vergonha nenhuma em dizer)

### 8.1 Isolamento de skill por agente no OpenCode não é confidencialidade

`action: skill` com `deny` oculta a skill do modelo e rejeita o carregamento **pelo tool
de skill**. Um agente com `read` amplo ainda consegue ler o `SKILL.md` como arquivo.
Portanto: `assign` é controle de exposição/atenção, não sandbox, não fronteira de
confidencialidade. `install`, `doctor` e a documentação devem dizer isso.

### 8.2 Análise estática não prova segurança

Instruções maliciosas podem não ter padrão detectável. Ausência de achados significa
"nada conhecido foi encontrado", não "confiável".

### 8.3 Permissões declaradas não são aplicadas pelo GAARA

O GAARA gera configuração para o host; quem aplica (ou não) é o host. O que o host não
suporta é listado como `unsupported`.

### 8.4 Sem sandbox universal

O MVP não isola execução de scripts de skill. Não há execução automática — e o usuário
que decidir rodar um script o faz por conta própria, fora do GAARA.

### 8.5 `approval_carried_forward` não é reavaliação semântica

Ao atualizar o scanner, o GAARA reescaneia e compara achados normalizados
(`rule_id`, `path`, `severity`, `evidence_sha256`). Achado novo, severidade maior ou
permissão ampliada ⇒ nova decisão. Regra nova **melhor escrita** que não muda o conjunto
de achados não pede confirmação — é intencional.

### 8.6 Confiança de projeto é por caminho + remoto

Repositório diferente no mesmo caminho e com o mesmo remoto herda a confiança.
Se isso for inaceitável para o usuário, a mitigação é `project untrust` antes de trocar
o diretório (documentado).

## 9. Invariantes testáveis

1. Nenhum script é executado em descoberta, importação, auditoria, geração ou doctor.
2. Nenhuma leitura de conteúdo sob `.gaara/` sem trust válido.
3. Nenhuma materialização de snapshot cujo hash divergiu.
4. Nenhuma política efetiva mais permissiva que a global.
5. Nenhum `uninstall` remove arquivo cujo hash difere do inventário.
6. Nenhum artefato gerenciado sem marcador/inventário correspondente.
7. Nenhum estado/lockfile parcialmente escrito após falha simulada (`SIGKILL` no meio).

Cada invariante tem teste dedicado na Fase 7; os de 1–4 são escritos já na Fase 1–3.
