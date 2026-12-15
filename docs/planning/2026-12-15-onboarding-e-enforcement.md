# Onboarding, enforcement e baseline de auditoria

> Design + plano para os 4 apontamentos da revisão externa (F1–F4). Verificados
> antes: todos **confirmados** (ver tabela no fim).

## Intent / why

Dois problemas de adoção e dois de confiança, todos confirmados com evidência:

- **F1** — o quickstart não entrega bundle: `init` cria perfil **vazio**, `install` não
  instala nada, e o `starter` (20 componentes) só funciona após `profile refresh
  starter --yes` + `profile use starter` + **20 enables** individuais + `install`.
- **F2** — nenhuma detecção da linha do host; a v1 (`opencode-ai`) ignora `permissions`
  silenciosamente, então todo agente fica com bash/edição/rede liberados sem aviso.
- **F3** — o adapter só traduz `network` e escopo de skill; `shell`/`edit`/`subagent`/`read`
  declarados em `agent.yaml` são descartados. Read-only é promessa de prompt.
- **F4** — `audit builtin/g-security` = **553 achados** do próprio conteúdo defensivo,
  sem baseline; todo enable re-aprova os mesmos 553.

O host **v2.2.0** suporta `permissions` com ações `shell, edit, subagent, read, glob,
grep, webfetch, websearch, skill` (lista ordenada, última casa vence) — então F3 é
enforcement real, não só doc (`docs/OPENCODE_SPIKE.md:161-172`).

## Goals

- **G1** — um caminho único e idempotente que deixa o bundle pronto a partir de HOME limpo.
- **G2** — `install`/`doctor` detectam a linha do host; avisam, e podem falhar fechado.
- **G3** — enforcement das permissões declaradas (`shell`/`edit`/`subagent`/`read`) via
  `permissions`, com teste de contrato; runtime validado por MANUAL_TESTS.
- **G4** — baseline versionada do pack builtin: só achado **novo** volta a alertar.

## Non-goals

- Sem reescrever o motor de auditoria nem as regras SEC-*.
- Sem automação de runtime do host (verificação de enforcement real fica manual).
- Sem PyPI, sem backend, sem novos hosts.

## Constraints

- Python 3.12+, stdlib. Linux/macOS/Windows (CI 3 SO). OpenCode v2 como host alvo.
- Não regride: suíte verde, ruff limpo, node 27/27.
- Cada caminho novo é **idempotente** e não toca env real sem confirmação.

## Decisions

- **D1 (F1) — caminho único = `gaara init --starter`.** Estende o `init` existente:
  cria dirs + `default`; com `--starter`: copia e **ativa** o perfil `starter`, habilita os
  20 builtins (snapshot+audit+register) e materializa no host. Idempotente (re-rodar = no-op).
- **D2 (F1) — trust = pack de starter (`builtin/*`).** O auto-approve no enable só ocorre
  para componentes `builtin/*` (o pack que fornece o perfil `starter`); o resumo do audit é
  sempre impresso. Qualquer componente não-`builtin/` volta ao fluxo normal de aprovação.
  (Testável no dev tree, onde a raiz do pack é `packages/` via `GAARA_PACKAGES_HOME`. A
  granularidade por achado fica no F4.)
- **D3 (F2) — detecção best-effort + fail-closed opcional.** Sonda o binário do host
  (env `GAARA_OPENCODE_BIN`, default `opencode`) via `--version`, parse do major. V1 (`<2`,
  linha `opencode-ai`) ou desconhecido → `doctor` mostra a linha e **avisa**; `install` avisa.
  Flag `--require-v2` faz `install`/`doctor` **falharem fechado** (exit ≠ 0).
- **D4 (F3) — enforçar.** Emitir regras `permissions:` derivadas de `agent.yaml`:
  `read`→`read`, `write`→`edit`, `shell`→`shell`, `subagent`→`subagent`,
  `network`→`webfetch`+`websearch`; `mcp` não tem ação no host → documentado como no-op.
  Efeitos (`allow`/`ask`/`deny`) passam direto. Manter as regras `skill`. Lista ordenada.
- **D5 (F4) — baseline versionada.** `packages/builtin-security-baseline.json` keyed pelo
  **conjunto de achados** do pack (exec-bit-insensitive) → suprime achados conhecidos;
  **novo** achado volta a exigir aprovação. O `digest` fica só como metadado informativo
  (o bit de execução é POSIX-only, então o digest não gateia). Um teste garante que o
  conjunto de achados casa com o pack atual (sem stale).
- **D6 — compat.** Linux/`default` inalterados; enforcement (F3) é mudança intencional e
  restritiva. CI 3 SO verde é o aceite.

## Mudanças por arquivo (provável)

- `src/gaara/cli/__init__.py` — `init --starter`; `--require-v2` em `install`/`doctor`;
  consumo da baseline no `_snapshot_and_audit`.
- `src/gaara/hostprobe.py` (novo) — sonda de versão do host (which + `--version` + parse).
- `src/gaara/adapters/opencode/__init__.py` + `src/gaara/adapters/base.py` — `DesiredAgent`
  ganha `permissions`; `_agent_artifact` emite as regras derivadas.
- `src/gaara/models/__init__.py` — se preciso, mapa ação→host (read/write/shell/subagent).
- `src/gaara/security/__init__.py` — supressão por baseline no `decide`/`reassess`.
- `packages/builtin-security-baseline.json` (novo) — baseline do pack builtin.
- `pyproject.toml` — force-include da baseline no wheel.
- Testes: `tests/integration/test_starter_pack.py` (init --starter de HOME limpo),
  `tests/integration/test_opencode_contract.py` (regras derivadas),
  `tests/unit/test_hostprobe.py`, `tests/integration/test_audit_baseline.py`.
- Docs: `README`, `docs/USAGE.md`, `docs/RELEASE.md` (V1×V2), `docs/MANUAL_TESTS.md`
  (enforcement real), `docs/SPEC.md` (enforcement + baseline), `CHANGELOG`.

## Riscos / têm que ser tratados

- **Enforcement muda artefatos** → contrato byte-level precisa refletir as novas regras;
  ordem "última casa vence" é crítica (deny depois de allow). Teste pina a ordem.
- **Sonda de host** pode não existir/atrasar → best-effort com timeout; sem binário =
  "desconhecido" (não explode). Nunca falhar por causa da sonda.
- **Baseline stale** → teste de igualdade do **conjunto de achados** falha se o pack
  mudar sem regenerar a baseline (exec-bit-insensitive, roda em todo SO).
- **Auto-approve por achado** → achados pinados ficam suprimidos; qualquer achado novo
  volta ao fluxo de audit. Keyed por achado, não por digest.
- **`init --starter` idempotente** → re-rodar não re-audita nem re-instala sem necessidade.

## Lotes

Ordem aprovada (valor para o usuário): **F1 → F2 → F3 → F4**.

1. **F1** — `init --starter` idempotente + teste de HOME limpo. Usa só a trust por digest
   (D2, comparando com `builtin-digests.json`) — **não** depende da baseline de F4.
2. **F2** — sonda de host + aviso/`--require-v2` + docs V1×V2. (Isolado.)
3. **F3** — enforcement das permissões + contrato + MANUAL_TESTS.
4. **F4** — baseline versionada de achados + supressão + teste de não-stale; generaliza D2.
5. **Fechamento** — docs/CHANGELOG, merge ff quando CI 3 SO verde.

## Elo com a revisão

| # | Verdito (verificado) | Fix |
|---|---|---|
| F1 | CONFIRMADO | D1+D2 → `init --starter` idempotente + teste HOME limpo |
| F2 | PARTLY (sem detecção = confirmado) | D3 → sonda + aviso/fail-closed + doc V1×V2 |
| F3 | CONFIRMADO (contrato existe) | D4 → enforçar via `permissions` + contrato |
| F4 | CONFIRMADO (553) | D5 → baseline keyed pelo conjunto de achados; só achado novo alerta |
