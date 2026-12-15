# Onboarding, enforcement e baseline — Implementation Plan

> **For agentic workers:** This plan is executed lote by lote (implementer + fresh reviewer
> per lote). Steps use `- [ ]`.

**Goal:** Entregar `gaara init --starter` idempotente (bundle pronto de HOME limpo),
detecção da linha do host com aviso/fail-closed, enforcement das permissões declaradas, e
uma baseline versionada que faz a auditoria só alertar em achado novo.

**Stack:** Python 3.12 (stdlib), pytest, GitHub Actions (3 SO).

**Spec:** `docs/planning/2026-12-15-onboarding-e-enforcement.md`

## Global Constraints

- Python 3.12+, stdlib. OpenCode v2 alvo. Linux/macOS/Windows; CI 3 SO.
- Não regride: bare `pytest` verde, ruff limpo, node 27/27.
- Caminhos novos idempotentes; nunca tocar env real sem confirmação.
- Gate roda como o CI: `pytest` (bare).

## Review Focus

- **`init --starter` idempotente** → re-rodar não re-audita/re-instala; pina por teste de HOME limpo + segunda execução = no-op.
- **Auto-approve do pack de starter (D2)** → só para id `builtin/*`; não-`builtin/` volta ao audit normal com aprovação explícita.
- **Enforcement (F3)** → ordem "última casa vence" é crítica; `deny` precisa vir depois de `allow`; teste de contrato pina a lista emitida.
- **Sonda de host (F2)** → best-effort; sem binário ⇒ "desconhecido", nunca exceção; timeout curto.
- **Baseline (F4)** → nunca suprimir além do **conjunto de achados** pinado (exec-bit-insensitive); teste de igualdade falha se o conjunto divergir do pack.

---

### Lote 1 — F1: `gaara init --starter`

**Files:** `src/gaara/cli/__init__.py`, `tests/integration/test_starter_pack.py` (ou novo).

- [ ] **Step 1: teste (falha primeiro)** — HOME limpo:
  `gaara init --starter` ⇒ perfil `starter` ativo; **20** componentes registrados (digest == pack pinado); `gaara install --host opencode` materializa ≥1 arquivo; `gaara doctor` = 0 problemas. Re-rodar `init --starter` ⇒ **no-op** (nada novo instalado, doctor 0).
- [ ] **Step 2: `init --starter`** — cria dirs + copia/ativa `starter` (reusa `_shipped_profile` + `profile use`); para cada um dos 20 builtins: `snapshot` + audit + register, **auto-approve só para `builtin/*`** (imprime o resumo do audit); não-`builtin/` exige `--yes`. Depois materializa (fluxo `install`).
- [ ] **Step 3: idempotência** — pular o que já está registrado/instalado com o mesmo digest.
- [ ] **Step 4: gate** — `pytest` bare, ruff check/format, node.
- [ ] **Step 5: commit** — `feat(cli): idempotent `init --starter` provisions the bundle`.

---

### Lote 2 — F2: sonda da linha do host + aviso/fail-closed + doc

**Files:** `src/gaara/hostprobe.py` (novo), `src/gaara/cli/__init__.py`, `tests/unit/test_hostprobe.py` (novo), `README.md`, `docs/USAGE.md`, `docs/RELEASE.md`, `docs/OPENCODE_SPIKE.md` (nota V1×V2).

- [ ] **Step 1: teste (falha primeiro)** — `probe()` com binário fake que imprime `opencode v2.2.0` ⇒ (`v2`, ok); binário `1.19.6` ⇒ `v1`; binário ausente ⇒ `unknown` (sem exceção).
- [ ] **Step 2: `hostprobe.py`** — `shutil.which(cmd)` (env `GAARA_OPENCODE_BIN`, default `opencode`); `subprocess.run([bin,"--version"], timeout=...)`; parse do major. Retorna estrutura `(line, version, supported: bool)`.
- [ ] **Step 3: doctor** — nova linha "host" mostrando a linha/versão; aviso se não-v2.
- [ ] **Step 4: install** — aviso (não fatal) se não-v2; flag `--require-v2` ⇒ exit ≠ 0.
- [ ] **Step 5: docs** — distinguir `@opencode/cli` (v2) de `opencode-ai` (v1); avisar que v1 ignora `permissions`.
- [ ] **Step 6: commit** — `feat(host): detect OpenCode line, warn or fail-closed on v1`.

---

### Lote 3 — F3: enforcement das permissões

**Files:** `src/gaara/models/__init__.py` (mapa), `src/gaara/adapters/base.py`, `src/gaara/adapters/opencode/__init__.py`, `src/gaara/cli/__init__.py` (`_desired_state`), `tests/integration/test_opencode_contract.py`, `docs/MANUAL_TESTS.md`.

- [ ] **Step 1: mapa `agent.yaml` → host** — `read→read`, `write→edit`, `shell→shell`, `subagent→subagent`, `network→webfetch`+`websearch`; `mcp` documentado no-op. Efeitos passam direto.
- [ ] **Step 2: `DesiredAgent.permissions`** — thread as permissões declaradas (não só `network`) do `agent.yaml` até o adapter.
- [ ] **Step 3: emissão** — `_agent_artifact` emite as regras na ordem correta (allow antes de deny; última casa vence), mantendo `skill`. Não emitir ação quando não declarada (default do host aplica).
- [ ] **Step 4: contrato** — atualizar `test_opencode_contract.py` para pinar a lista exata incluindo `shell`/`edit`/`subagent` derivados; um teste com `shell: deny` e um com `subagent: allow`.
- [ ] **Step 5: MANUAL_TESTS** — passo de verificação real (agente com `shell: deny` não executa shell).
- [ ] **Step 6: commit** — `feat(adapter): enforce declared agent permissions (shell/edit/subagent) in opencode`.

---

### Lote 4 — F4: baseline versionada de achados

**Files:** `packages/builtin-security-baseline.json` (novo), `src/gaara/security/__init__.py`, `src/gaara/cli/__init__.py`, `pyproject.toml`, `tests/integration/test_audit_baseline.py` (novo).

- [ ] **Step 1: teste (falha primeiro)** — baseline cobre o pack pinado; um achado **novo** (fixture alterada) ⇒ volta a exigir aprovação; **conjunto de achados** diferente do pack (pack/regra mudou) ⇒ teste falha.
- [ ] **Step 2: gerar a baseline** — do `audit builtin/*` atual, keyed pelo **conjunto de achados** de cada builtin (`digest` fica só como metadado informativo); formato estável (`rule`, `path`, `line`).
- [ ] **Step 3: supressão** — `security.decide`/`reassess` ignora achados presentes na baseline para o componente pinado; só `novo` conta para approve/block.
- [ ] **Step 4: wheel** — `force-include` da baseline.
- [ ] **Step 5: gate + commit** — `feat(security): versioned builtin findings baseline (only new findings alert)`.

---

### Lote 5 — Fechamento

- [ ] Docs (README/USAGE/SPEC/CHANGELOG/ACCEPTANCE), digests/matriz regenerados se preciso.
- [ ] Merge ff em `main` quando a matriz 3 SO estiver verde; push.

## Self-Review

- **Spec coverage:** G1→Lote1, G2→Lote2, G3→Lote3, G4→Lote4.
- **Step scan:** cada step é acionável/checável; corpos são do builder, assinaturas pinadas.
- **Review Focus:** idempotência, finding-set-gate, ordem de permissões, best-effort da sonda e
  não-stale da baseline têm teste/step dono.
- **Proportion:** plano ≈ design; sem transcrição de corpo inteiro.
