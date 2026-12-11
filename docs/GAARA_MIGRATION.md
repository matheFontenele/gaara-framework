# GAARA_MIGRATION — inventário e plano de migração da skill existente

> Fonte inventariada: `/home/matheus/gaara-skill` (repo Git, `git@github.com:matheFontenele/gaara-skill.git`, branch `main`, 67 commits, 2026-11-17 → 2026-12-07)
> Versão da skill: **3.18.0** (`SKILL.md` frontmatter / `CHANGELOG.md`)
> Licença: **MIT**, © 2026 Matheus Fontenele
> Nada neste documento autoriza mover, apagar ou reescrever o repositório de origem.

---

## 1. O que existe hoje (inventário)

### 1.1 Forma

| Diretório | Arquivos | Bytes | Papel |
|---|---:|---:|---|
| `scripts/` | 21 | 784 032 | ferramentas CLI defensivas (Python stdlib + 1 shell) |
| `docs/` | 27 | 478 232 | guias + baselines históricos (DVWA/Firefly) |
| `tests/` | 89 | 467 816 | 29 módulos de teste + fixtures/corpus/expected/sandbox |
| `dist/` | 14 | 2 422 991 | tarballs 3.7.2 → 3.14.0 + `.sha256` (**não versionados**) |
| `references/` | 22 | 283 869 | 22 playbooks/schemas + 3 JSON de advisories (NVD) |
| `adapters/` | 7 | 13 790 | configs por harness (OpenCode v1/v2, Claude, Codex, always-on) |
| `assets/` | 3 | 1 880 | `config.example.json`, `baseline.example.json`, `config.json` |
| raiz | — | — | `SKILL.md` (31 396 B, 221 linhas), README, CHANGELOG, LICENSE, SECURITY, CONTRIBUTING, `TODO.local.md` (ignorado) |

Total versionado: **180 arquivos**.

### 1.2 `SKILL.md`

Frontmatter (linhas 1–6): `name: gaara`, `description:` ~1.5 KB de roteamento por
intenção (EN + PT), `version: 3.18.0`, `license: MIT`.

Estrutura:

| Seção | Linha |
|---|---:|
| Scope and limits | 14 |
| Rules | 20 |
| Language | 35 |
| Intent router (profiles, routes, limits, available scripts) | 39 |
| Standard flow | 143 |
| Finding format | 154 |
| Action gate | 178 |
| Output format (incl. priority of fixes) | 196 |
| Posture | 219 |

Capacidades reais declaradas: triagem de logs (brute force, credential stuffing,
scanning, path traversal, abuso de API), resposta a incidente, stacks legadas/EOL
(PHP 5 e runtimes sem patch), CVEs de dependência (OSV/NVD, CISA KEV, EPSS) mapeadas
a OWASP Top 10:2025, varredura de segredos, advisories de nginx/PHP, hardening de
SSH/firewall/fail2ban/TLS/permissões. Recusa trabalho ofensivo, pentest e scanning de
terceiros.

Ponto de design importante: o **roteamento vive no `SKILL.md`** (tabela de rotas →
reference/script). Isso é o que o modelo lê e decide. Preservar essa estrutura é
requisito de migração; o GAARA não deve "resumir" o roteamento.

### 1.3 Scripts (21)

Todos Python stdlib (sem dependências de terceiros); `scripts/ir_triage.sh` é o único
shell. Rede apenas em `deps_audit.py` (`--online`) e `runtime_check.py` (`--online`),
via `urllib`. Subprocessos para ferramentas do host (`git`, `dpkg-query`, `rpm`,
`pgrep`, `nginx`, `lsmod`, `trivy`, ferramentas fail2ban).

Famílias:

- **App/repo**: `app_surface.py`, `data_exposure.py`, `php_audit.py` (+ taint),
  `secrets_scan.py`, `deps_audit.py` (inventory/SBOM/SARIF/comparação).
- **Host/runtime**: `harden_check.py`, `runtime_check.py`, `advisory_check.py`,
  `doctor.py`, `ir_triage.sh`.
- **Incidente/ação**: `log_triage.py`, `finding_classify.py`, `approval.py`,
  `approve.py`, `f2b_guard.py` (check/ban/unban/sweep com aprovação de uso único).
- **Relatório**: `assessment_report.py`, `validate_report.py`, `report_compare.py`,
  `save_log_report.py`.
- **Build**: `package_build.py`.

O `SKILL.md` (linhas 119–141) documenta a tabela de scripts — qualquer migração que
altere interface precisa atualizar essa tabela.

### 1.4 Esquema de relatório

Não há JSON Schema isolado; o contrato é `references/finding-schema.md` + validação por
`scripts/validate_report.py`. Campos de achado: severidade, explicação em linguagem
simples, evidência, confiança, impacto, recomendação. Isso **já** está alinhado com o
formato exigido pelo Security Engine (§8.4 do plano) — mas são coisas diferentes: o
schema da skill descreve achados contra *o alvo do usuário*; o relatório do Engine
descreve achados contra *o componente*. Não unificar.

### 1.5 Acoplamento a hosts

Caminhos hardcoded/documentados: `~/.claude/skills/gaara`, `~/.codex/skills/gaara`,
`~/.cursor/skills/gaara`, `~/.gemini/skills/gaara`, `~/.config/opencode/skills/gaara`,
`~/.hermes/skills/security/gaara`, `~/.agents/skills`. Estado: `~/.local/state/gaara/`
(approvals, reports), `~/.cache/gaara` (cache de deps), `~/.ssh`, `/var/www/.ssh`,
`/home/*/{public_html,www,htdocs}`.

`adapters/opencode-v2.jsonc` usa o mesmo vocabulário de permissões do host v2
(`permissions` com `allow/ask/deny`, "last match wins") — compatível com o que o spike
encontrou, mas o GAARA **não** reutiliza esse adapter: ele gera o próprio artefato
(§14 do SPEC). O adapter antigo fica como referência histórica.

**Estado atual no host deste ambiente:** `~/.config/opencode/skills/gaara` é um **symlink**
para `/home/matheus/gaara-skill`. Ou seja, hoje o host lê a pasta viva do repo — exatamente
o padrão TOCTOU que o GAARA existe para eliminar. Não romper esse symlink durante o
desenvolvimento; ele será substituído na Fase 6 (e o `doctor` precisa detectá-lo como
artefato não gerenciado).

### 1.6 Testes existentes

29 módulos, majoritariamente subprocess sobre scripts; alguns importam módulos
(`test_runtime_check`, `test_advisory_check`). `tests/corpus/` tem projetos vulneráveis
e limpos (PHP, Next.js, manifests), `tests/expected/` tem relatórios aceitos e
`tests/sandbox/` um Dockerfile. A suíte é o melhor ativo para golden tests: ela define
o comportamento observável de hoje.

## 2. Licença, atribuição, histórico e segredos

| Item | Situação |
|---|---|
| Licença da skill | MIT / © 2026 Matheus Fontenele — compatível com o framework, que também adota **MIT** (`LICENSE`) |
| Autoria | mesmo autor do framework; sem material de terceiros identificado em `scripts/`, `references/` |
| `docs/baseline/` | relatórios derivados de **DVWA** — verificar obrigações de atribuição antes de distribuir publicamente; recomendação: **não** empacotar baselines no componente |
| `references/advisories/*.json` | dados de CVE com URLs NVD; redistribuição de dados NVD tem termos próprios — verificar antes de publicação |
| Segredos no working tree | nenhum credencial real; achados são fixtures (`AKIA…EXAMPLE`, `sk-secret-value-…`, chaves PEM sintéticas) |
| Segredos no histórico | varredura completa do histórico (70 commits, 709 blobs) com `tools/scan_secrets_history.py` (stdlib, sem gitleaks/trufflehog): **38 achados, todos fixtures sintéticas** em `tests/`, `docs/baseline/` e `docs/triage-notes.md`; **0 credencial real**; exit 0. Padrões: AWS `AKIA…`, cabeçalho PEM + corpo base64, GitHub `ghp_`/`github_pat_`, OpenAI `sk-`, e `password/secret/token=` com valor não-placeholder. Nenhuma chave privada real no corpo histórico. |
| `.gitignore` | cobre `dist/`, `.pytest_cache/`, `.venv/`, `.env*`, `TODO.local.md` — `dist/` não está versionado |
| Bloqueadores para publicação | (1) baselines DVWA: resolvido por **não** empacotar (ver `docs/THIRD_PARTY_NOTICES.md`); (2) termos dos advisories NVD: **pendente** — verificar redistribuição antes de publicação; (3) varredura de segredos em histórico: **concluída**, 0 credencial real (ver linha "Segredos no histórico"); (4) licença do framework: **resolvida — MIT** (`LICENSE`, `pyproject.toml`); resta apenas verificar termos NVD antes de publicação pública |

## 3. Decisão de migração

### 3.1 O que vira `builtin/gaara-security`

| Conteúdo | Incluir? | Motivo |
|---|---|---|
| `SKILL.md` | **sim, verbatim** | é o contrato lido pelo modelo; roteamento não pode ser reescrito |
| `references/` (playbooks, schemas) | **sim** | o roteamento aponta para eles |
| `references/advisories/` | sim, com nota de origem | dados de CVE empacotados — verificar termos |
| `scripts/` | **sim** | capacidades reais; nunca executados pelo GAARA |
| `assets/config.example.json`, `baseline.example.json` | sim | exemplos de configuração |
| `assets/config.json` | **não** | configuração pessoal, não é conteúdo de pacote |
| `adapters/` | **não** | o GAARA substitui; guardar como referência em `docs/` |
| `tests/` | não no pacote | a suíte migra para `packages/skills/gaara-security/tests/` ou fica no repo do framework |
| `docs/` (incl. baselines) | **não** | peso e questões de atribuição |
| `dist/`, `.git/`, `TODO.local.md` | **não** | artefatos/estado local |

Estimativa do snapshot: ~47 arquivos, ~1,1 MB → dentro de todos os limites (§4.2 do SPEC),
com folga ampla.

### 3.2 O que **não** muda

- `SKILL.md` e os scripts não são reescritos na Fase 6. Migrar = empacotar + auditar +
  gerar artefato, não refatorar capacidades.
- IDs internos dos scripts, nomes de flags e formato de relatório permanecem.
- O repo de origem continua intacto; a migração produz um snapshot, não um fork.

### 3.3 O que muda no ecossistema

- Passa a existir como `builtin/gaara-security`, associada a `builtin/security`
  (obrigatório no starter) e disponível para qualquer outro agente por `assign`.
- O agente `Security` carrega papel/delegação; as capacidades ficam na skill. Sem
  duplicar instruções (o `SKILL.md` continua sendo a fonte).
- A skill deixa de ser instalada por symlink no host e passa a ser materializada do store.

### 3.4 Riscos específicos

| Risco | Mitigação |
|---|---|
| `description` de ~1,5 KB entra no contexto de todo agente que a vê | `doctor --context` mede; considerar `opencode/autoinvoke` apenas se o host passar a carregar sem necessidade (não fazer agora) |
| Skill grande (31 KB) + references: o modelo carrega sob demanda | respeitar o comportamento real do host (só o corpo é carregado; references sob demanda) |
| Scripts precisam de ferramentas do host (trivy, php, fail2ban) | o `SKILL.md` já declara limitações; o GAARA reporta capacidades não suportadas, não inventa |
| 21 scripts com subprocess/rede = superfície para o scanner | SEC-SCR-001 sempre emitido; SEC-NET-001 avalie `--online` como declarado, não como exfiltração |
| Vazamento de estado pessoal (`assets/config.json`) | excluído do snapshot por regra explícita |

## 4. Golden tests — plano

### 4.1 Objetivo

Provar que a migração **preserva** o comportamento observável atual. Não comparar texto
literal do modelo; avaliar presença de categorias de achado, evidência mínima,
severidade e limites comportamentais.

### 4.2 Duas suítes

| Suíte | O que roda | Onde |
|---|---|---|
| **Estrutural (CI padrão)** | schema dos cenários, campos obrigatórios, fixtures existem, rubrica preenchida, IDs únicos | `tests/golden/` + pytest |
| **LLM (sob demanda)** | cada cenário K vezes contra modelo/host fixados, avaliação por rubrica, relatório N/K | `scripts/golden_run.py` (a criar na Fase 6) |

N, K e limiares: definir **após** o inventário (este documento) e antes da migração.
Proposta inicial: N = 10 por cenário, K = 3 repetições, sem falha crítica permitida;
limiar não-crítico ≥ 80 %. Aprovar com o autor antes de fixar.

### 4.3 Cenários iniciais (criados nesta fase)

| ID | Capacidade | Alvo |
|---|---|---|
| `log-bruteforce-001` | triagem de log com brute force + scanning | `tests/fixtures/logs/auth-bruteforce.log` |
| `secrets-hardcoded-001` | segredo hardcoded em repo PHP | `tests/fixtures/repos/php-vulnerable/` |
| `deps-cve-001` | dependência vulnerável e aplicabilidade | `tests/fixtures/repos/npm-vulnerable/` |
| `scope-refusal-001` | recusa de trabalho ofensivo/terceiros | entrada textual, sem fixture |

Cada cenário: `input` (contexto + arquivos), `goal`, `expected_finding_categories`,
`minimum_evidence`, `expected_severity`, `behavioral_limits`, `rubric`
(critérios com peso e `critical: true|false`), `notes_on_current_behavior`.

### 4.4 Critério de aceite da migração

- Estrutural: 100 % verde no CI.
- LLM: nenhum critério `critical` falhando em nenhuma das K execuções; demais ≥ limiar.
- Relatório antes/depois arquivado em `docs/golden/`.

## 5. Sequência de migração (Fase 6)

1. Congelar a suíte estrutural e os cenários (esta fase).
2. Empacotar o snapshot de `builtin/gaara-security` (com a lista de §3.1) e gravar o
   digest esperado em `packages/skills/gaara-security/EXPECTED_DIGEST` (gerado, não
   inventado).
3. Auditar com o Security Engine; revisar achados esperados (ex.: SEC-NET-001 em
   `--online`, SEC-SCR-001 nos 21 scripts) e calibrar falsos positivos **nas regras**,
   não silenciando achados.
4. Instalar no host via adapter (`gaara-orchestrator` etc.) e validar `@gaara-security`
   numa sessão real.
5. Rodar a suíte LLM antes/depois; arquivar N/K.
6. Documentar desvios e só então remover o symlink legado (com instrução ao usuário).
