# SKILL_PROVENANCE — Piloto de skills externas (T4)

> Inventário de proveniência das skills externas do piloto, conforme T4 do briefing e
> `PLANO_TESTES_SKILLS_GAARA.md` §4.1/§4.4/§14-Etapa 1. **Nada foi instalado no host real
> nem executado.** Import feito em ambiente isolado (`/tmp/opencode/pilot`).

## Fonte

| Campo | Valor |
|---|---|
| Repositório | `https://github.com/obra/superpowers` |
| Commit fixado | `22f0b463e7a5e579904dd6211a520321035526f7` (HEAD no momento do inventário) |
| Licença | MIT, Copyright (c) 2025 Jesse Vincent |
| Cópia local | `/tmp/opencode/superpowers-src` (descartável) |
| Importador | GAARA `skill add` → snapshots em store isolado |

**Divergência de namespace (briefing T2):** o contrato implementado aceita apenas
`builtin|local` (`ID_PATTERN`). As skills externas entram como **`local/<name>`** com
`provenance = git_checkout` e a origem upstream (URL + commit + licença) preservada aqui e no
`NOTICE`. Estender para `git/<slug>` exigiria mudar modelos, registry, mapeamento de ID para o
host e testes — adiado (menor mudança compatível).

## Inventário por skill

Todas: `scope=global`, `provenance=git_checkout`, `enabled=true`, `audit_status` ativo,
**nenhuma `blocked`**, scanner `0.2.0`, ruleset `2`.

| id | digest | audit | files/bytes | veredito |
|---|---|---|---|---|
| `local/brainstorming` | `sha256:4d735142…9fa2e473` | `audited_with_findings` — `SEC-SEC-001`×25 (medium), `SEC-SCR-001`×3 (info) | 8 / 79 470 | **adaptar** |
| `local/writing-plans` | `sha256:b54fd8c3…b472f12f` | `audited_no_findings` | 1 / 10 335 | **adaptar** |
| `local/systematic-debugging` | `sha256:bbd9b1f2…d1ed3f91` | `audited_with_findings` — `SEC-SCR-001`×2 (info) | 6 / 29 057 | **adaptar** |
| `local/test-driven-development` | `sha256:81856b5d…9402b4` | `audited_no_findings` | 2 / 17 846 | **usar como está** |
| `local/verification-before-completion` | `sha256:bbe922a9…d8d153de` | `audited_no_findings` | 1 / 3 646 | **usar como está** |

### Detalhe T4

**`local/brainstorming`** — gatilho agressivo ("You MUST use this before any creative work…");
HARD-GATE que bloqueia construir antes do doc aprovado; **efeitos reais**: grava
`docs/superpowers/specs/…-design.md` (commitado), inicia **servidor node** local
(`scripts/server.cjs`, `start-server.sh`/`stop-server.sh` com `rm -rf`), e **dispatche de
subagente**. Lançamentos específicos de host (Claude Code/Codex/Gemini). 28 achados. Veredito:
**adaptar** — remover/limpar servidor node e snippets de outros hosts antes de uso; os 25
`SEC-SEC-001` são referências a credenciais/caminhos em JS/SH.

**`local/writing-plans`** — sem achados, mas depende de 3 skills fora do conjunto
(`superpowers:using-git-worktrees`, `subagent-driven-development`, `executing-plans`) e o plano
grava `docs/superpowers/plans/…` com passos `git add`/`git commit`. Veredito: **adaptar** —
acoplamento cruzado e commits exigem revisão.

**`local/systematic-debugging`** — refs a `test-driven-development` e
`verification-before-completion` (no conjunto) + auxiliares locais; trechos macOS-específicos
(`security list-keychains`, `codesign`); instrumentação diagnóstica. Sem efeitos destrutivos
próprios. Veredito: **adaptar** (trechos macOS e cross-refs).

**`local/test-driven-development`** — sem achados, sem escritas/commits próprios; roda suítes e
manda remover código de produção escrito antes do teste. Cross-ref incidental
`writing-skills`. Veredito: **usar como está**.

**`local/verification-before-completion`** — sem achados; exige evidência (comando/saída/exit
code) antes de declarar conclusão. Sem escritas/commits. Veredito: **usar como está**.

## Referências cruzadas fora do conjunto (dependências a resolver antes do uso)

- `brainstorming` → `writing-plans` (exigido após aprovação do design).
- `writing-plans` → `using-git-worktrees`, `subagent-driven-development`, `executing-plans`.
- `systematic-debugging` → `test-driven-development`, `verification-before-completion`.

## Licença / atribuição

Superpowers é **MIT © 2025 Jesse Vincent**. Distribuir/redistribuir exige manter o aviso de
copyright + permissão. O piloto importa para o store **local do usuário** (não redistribui no
wheel). Ver `docs/THIRD_PARTY_NOTICES.md` (a atualizar quando houver redistribuição).

## Riscos e mitigação

| Risco | Mitigação |
|---|---|
| `brainstorming` roda servidor node / `rm -rf` / faz commits | GAARA **nunca executa scripts**; associação é exposição, não autorização. Uso no piloto só com permissões do host + confirmação. Veredito "adaptar" antes de uso real. |
| Cross-deps para skills não importadas | Importar individualmente ou adaptar (T5) antes do Cenário B; registrar diff. |
| Trechos de outros hosts (Claude/Codex/Gemini, macOS) | Adaptação em cópia `local/` com diff vs upstream (T5); não editar snapshot. |

## Próximo

Etapa 4 (validação do adaptador) em host isolado; Etapa 5 (projeto real) depende de D4 (repo) e
D5 (modelo) do dono. Ver `docs/DECISIONS.md`.