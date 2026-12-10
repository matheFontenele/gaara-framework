# Design — Painel GAARA interativo (add/remove pelo OpenCode) (2026-12-10)

## Objetivo
Gerenciar do próprio painel: por agente, **adicionar/remover skills** (e, depois,
adicionar/remover agentes), sem sair do OpenCode.

## Constraint (medido)
- O plugin roda **JS no host** (bun); a lógica é **Python (CLI)**.
- Provar: o plugin **consegue** executar processos (`node:child_process` OK).
- Hoje **não existe** `gaara` no PATH; `python -m gaara` falha (sem `__main__.py`).
  → o plugin precisa de um **caminho de execução** do GAARA confiável.

## Como o plugin acha o GAARA
`gaara plugin install` grava um `runner.json` no dir gerenciado do plugin:
```json
{ "command": ["/abs/…/bin/python", "-m", "gaara"] }
```
Regra: usa `shutil.which("gaara")`; senão `[sys.executable, "-m", "gaara"]`.
Para `-m gaara` funcionar, adicionar `src/gaara/__main__.py` (`from gaara.cli import main; main()`).
`plugin uninstall` remove junto. Fallback: sem `runner.json` ou spawn falhando → toast de erro,
painel continua **somente leitura**.

## UX (MVP)
1. Comando no `keymap.layer`: id `gaara.manage`, título "Gaara: gerenciar skills do agente",
   bind `ctrl+g`, disponível na palette.
2. `dialog.select` — escolher **agente** (lista `gaara-*`).
3. `dialog.select` — escolher **skill**: opções agrupadas em "Atribuídas" (ação = remover) e
   "Disponíveis" (ação = adicionar). Fonte: `data.location.skill.list` + `agent.permissions`.
4. Ao escolher: spawn `runner.command` + `agent skills add|remove <agent> <skill> --apply`
   (add já habilita+instala); `toast` com o resultado; `refresh` re-renderiza.
   - remove → `agent skills remove` (não desinstala; só desatribui). Desinstalar fica explícito
     num passo futuro.

## Tasks (TDD onde der)
- **T1** `src/gaara/__main__.py` + teste de import.
- **T2** `plugin install` grava `runner.json`; `uninstall` remove; teste em `test_hostplugin.py`.
- **T3** painel: `runner.json` reader + keymap `gaara.manage` + fluxo dialog.select → spawn → toast.
- **T4** smoke headless (carrega sem erro) + docs (`USAGE.md`).

## Riscos / regras
- **Interação é inverificável headless**: só carregamento é provado no gate; clique/teclado = você.
- Concorrência: o spawn roda `gaara install` (seguro sob `host.lock`); o TUI não trava (spawn
  fora do render).
- Só chama o próprio `gaara` do usuário — nunca comanda host de terceiros.
