# Relatório — Pendências 1 & 2 (defaults de modelo + fonte única de estado) — 2026-12-11

## Resumo
Concluídas as duas tarefas do pedido de execução, em branch `fix/model-defaults-and-state-source`
(6 commits locais, **não** pushados):

- **Tarefa A** — o pack não declara mais `model:`; modelo vem de override do perfil / padrão do host.
- **Tarefa B** — o **perfil** é a fonte única de `enabled`; o **store** guarda só fatos. Inclui
  `gaara migrate`, `gaara profile refresh`, `validate --strict` e `doctor` de divergência.
- Extra: pacote `builtin/gaara-security` atualizado para v3.18.0 (fonte `dae5746`), com
  commit autorizado pelo dono.

Não foi mergeado/pushado. Verificação no ambiente real fica a cargo do dono (Seção manus).

## Ambiente
- SO Linux · GAARA (branch `fix/model-defaults-and-state-source`) · OpenCode v2.2.0 · modelo alvo `9router/Orquestrador`.
- Gate final: **339 pytest**, `ruff check` limpo, `ruff format --check` limpo (113), node **12/12**.

## Arquivos criados ou alterados (por área)
- Pack: `packages/agents/*/agent.yaml` (8, sem `model:`), `packages/builtin-digests.json`,
  `packages/skills/gaara-security/**` (v3.18.0), `docs/SPEC.md`, `docs/USAGE.md`.
- Estado: `src/gaara/registry.py` (sem `Component.enabled`; `legacy_enabled`), `src/gaara/resolver/__init__.py`
  (`delegates_to_disabled`), `src/gaara/cli/__init__.py` (`_enable`/`_disable`→perfil; `_desired_state`/`list`
  por perfil; `migrate`; `profile refresh`; `validate --strict`; doctor divergência).
- Testes: `tests/integration/test_profile_enabled_source.py` (novo), `test_migrate_refresh_doctor.py` (novo),
  `test_starter_pack.py`, `test_phase1/3/4/5.py`, `test_slice.py`, `tests/unit/test_resolver.py`, `test_trust.py`.
- Docs: `docs/SPEC.md`, `docs/ARCHITECTURE.md`, `docs/USAGE.md`, `docs/ACCEPTANCE.md`, `docs/ROADMAP.md`,
  `docs/THIRD_PARTY_NOTICES.md`, `docs/GAARA_MIGRATION.md`, `CHANGELOG.md`.

## Comandos executados e resultados
- `pytest -o addopts="" -q` → `339 passed`, rc 0.
- `ruff check .` → `All checks passed!`, rc 0.
- `ruff format --check .` → `113 files already formatted`, rc 0.
- `node --test src/gaara/plugin/opencode/agents.test.mjs` → `# pass 12 # fail 0`, rc 0.
- Smoke (env temporário): `gaara migrate` dry-run mostra diff; `--yes` grava perfil + backup
  (`p.yaml.<utc>.bak`) + remove `enabled` do store; 2ª execução = "nothing to migrate".
  `gaara validate` = 6 `delegates_to_disabled`, rc 0; `validate --strict` rc 2.

## Testes
- Executados: todo o gate acima (339 pytest).
- Não executados: verificação de runtime no host real (TUI) — delegada ao dono (Seção manus).
- Bloqueados: nenhum.

## Decisões tomadas
- **Pack sem `model:`** — precedência: override do perfil (`agent model set` → `models:`) > padrão do host.
  `reset` volta ao override ausente (perfil/host), nunca a um id fixado pelo pack.
- **Perfis config-only** — perfis vivem só em `~/.config/gaara/profiles/`; **não** há resolução read-only do
  pack nem cópia na instalação. Perfil embutido obsoleto: `gaara profile refresh <nome>` (cópia pontual + backup).
- **Store = fatos** (snapshot/hash/audit/aprovação/proveniência); `enabled` movido para o perfil (alinha SPEC §3.2/§11).
- **Severidade `delegates_to`**: inexistente = fatal (`delegates_to_missing`, rc 2); conhecido-mas-desabilitado =
  aviso (`delegates_to_disabled`, rc 0); `validate --strict` escala o aviso para rc 2.
- **M4** (OpenCode sem `model:`) é suposição não verificada; prosseguimos e o dono valida na TUI.
- **gaara-security 3.18.0** commitado (WIP aprovado pelo dono), com commit/versão/digest/docs propagados.
- **Ambiente real**: `builtin/explorer` estava em `9router/lite-models` (fora no upstream) → setado para
  `9router/Orquestrador` com `--apply` (autorizado). Corrige o fluxo de segurança que delegava ao explorer.

## Divergências em relação aos planos
- SPEC §8.2 lista 4 camadas (`defaults → global → project → CLI overrides`). O código trata o override
  (`agent model set`) como o mapa `models:` do perfil; não existe camada separada de override da CLI. Mantido
  o comportamento atual (mínimo, satisfaz os critérios); registrado como decisão adiada.
- Hipótese inicial da Seção 3 ("install copia perfis") era falsa: perfis **nunca** foram copiados; o
  `starter.yaml` do usuário é cópia manual. Ajustado para config-only + `profile refresh`.

## Limitações, riscos e falsos positivos
- **M4 não verificado** (regra §2.5): agente sem `model:` herdar o padrão do host é suposição; validar na TUI.
- **Ordem de migração importa**: com o perfil como fonte, `gaara install` no ambiente real REMOVERIA
  researcher/reviewer/designer (hoje habilitados só no store) até rodar `gaara migrate`. Rodar migrate ANTES de install.
- `install` agora ignora toggles do store — comportamento novo e intencional.
- `tests/golden/scenarios/*.yaml` mencionam "3.14.0" em prosa não assertada — deixado (histórico).
- ACCEPTANCE: critério "perfis embutidos não copiados" documentado, sem teste direto (só o caminho de cópia é testado).
- `docs/SPEC.md` §11 ainda referencia "§8.4" inexistente (pré-existente, fora de escopo).

## Perguntas ao dono
- Push/merge da branch? (autorizado só commit local nesta tarefa.)
- Confirmar na TUI o comportamento sem `model:` (Seção manus, passo 8).

## Próximos passos propostos
1. Dono roda a verificação manual abaixo (backup → migrate dry-run → apply → validate/doctor/install → TUI).
2. Se ok, push + abrir PR/merge de `fix/model-defaults-and-state-source`.
3. (Ideia, §6) registrar um "tier" portátil de modelo (`lite|default|strong`) no manifesto para quem não
   configurar override — a remoção do modelo do `explorer` tem custo para quem depende do default.

---

## Verificação manual no ambiente real (dono)
1. Backup de `~/.config/gaara`, `~/.local/state/gaara`, `~/.config/opencode/agents/`.
2. `export GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages; gaara migrate` (dry-run) — conferir diff
   (deve habilitar no perfil `skills-pilot`: researcher, reviewer, designer + skills code-review/web-research/ui-ux-pro-max).
3. `gaara migrate --yes`.
4. `gaara validate` → rc 0; `gaara doctor` → 0 problemas.
5. `gaara list` → os mesmos 8 agentes habilitados.
6. `gaara install --host opencode` → os 8 `gaara-*.md` mantêm os modelos atuais (overrides do dono).
7. TUI: `/gaara_agents` alterna um agente; estado persiste após reload.
8. TUI: `gaara agent model reset <agente>` → NÃO aparece "Model is unavailable" (cai no padrão do host/perfil).