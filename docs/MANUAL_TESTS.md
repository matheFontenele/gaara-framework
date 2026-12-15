# MANUAL_TESTS — checagens de runtime na TUI do OpenCode

**Checklist manual, não automatizado.** Estes itens exigem a TUI do OpenCode com modelo
real (credencial + sessão interativa), portanto **não** rodam no CI nem em `pytest`.
Rodar quando houver credencial de modelo (ver `docs/OPENCODE_SPIKE.md` §7, que lista o que
ainda depende de execução real).

Pré-requisitos: GAARA instalado (`gaara install`), plugin do painel instalado
(`gaara plugin install`) e ao menos um perfil ativo com os agentes do starter.
Use um `GAARA_OPENCODE_CONFIG_HOME` isolado para não sujar o host real.

Registre o resultado de cada item; para cada um, anote o **comando/passo** e a
**evidência** (saída observada, captura, id) — sem evidência, não conta como verificado.

## Cabeçalho de execução

| Campo | Valor |
|---|---|
| Data | |
| Versão OpenCode (`opencode --version`) | |
| Versão GAARA (commit / `pip show gaara-framework`) | |
| Perfil ativo | |
| Resultado geral | |

## 1. Painel renderiza e o diálogo de perfil cabe

- **Checagem:** a sidebar do plugin renderiza e `/gaara_profile` abre um diálogo com o
  conteúdo **compacto** (uma linha por agente: on/off, modelo, nº de skills) — sem
  cortar linhas nem exigir rolagem.
- **Passos:** abrir OpenCode → confirmar a sidebar → digitar `/gaara_profile`.
  Para o detalhe completo, rodar fora da TUI: `gaara profile show <nome> --full`.
- **Evidência:** captura do diálogo + confirmar que o rodapé/política aparece inteiro.

## 2. `/gaara_doctor` mostra score e drift

- **Checagem:** `/gaara_doctor` exibe a nota de saúde (`saúde: N/100`) e o drift do host
  agregado por componente (integridade do store, divergência por componente).
- **Passos:** digitar `/gaara_doctor`. Comparar com `gaara doctor` no terminal.
- **Evidência:** captura do toast/diálogo com a nota; divergências listadas (ou "none").

## 3. Subagente roda e o spinner gira ao delegar

- **Checagem:** ao delegar de um agente para um subagente, o subagente realmente executa
  e o spinner gira durante a delegação (não trava nem termina imediatamente).
- **Passos:** iniciar sessão com `builtin/orchestrator` → pedir uma tarefa que delegue
  (ex.: "revise este arquivo") → observar a transição para o subagente.
- **Evidência:** nome do subagente invocado + captura durante a delegação + resultado final.

## 4. Skill concedida carrega/executa para o agente

- **Checagem:** uma skill atribuída no perfil é carregada e usada pelo agente que a
  recebeu (e **não** por quem não a recebeu — é escopo de exposição, não confidencialidade).
- **Passos:** com um agente que tenha a skill (ex.: as skills `g-reviewer`, `g-tester`,
  `g-debugger` atribuídas aos agentes `reviewer`/`tester`/`debugger` no starter), pedir
  `@<skill-id>` ou uma tarefa que a invoque;
  confirmar que ela é anunciada e o corpo entra no contexto.
- **Evidência:** qual skill, qual agente, e a saída demonstrando o carregamento.

## 5. `webfetch`/`websearch` alcançáveis para o researcher

- **Checagem:** o agente `researcher` (com `network: allow`, emitido como `webfetch`+`websearch`
  em `permissions:`) consegue chamar as duas ferramentas.
- **Passos:** iniciar sessão com `builtin/researcher` → pedir um fetch de URL e uma busca
  → confirmar as respostas.
- **Evidência:** URL buscada/buscada + trecho de resultado (ou o erro exato, se a rede falhar).

## 6. M4 — agente sem `model:` herda o padrão do host

> Fecha o item **M4** (herdar o modelo do host era suposição não verificada), registrado
> em `docs/OPENCODE_SPIKE.md` §8 e em
> `docs/planning/2026-12-11-pendencias-1-2-report.md` §"Limitações".

- **Checagem:** um agente do pack **sem** `model:` (e sem override `models:` no perfil)
  herda o modelo padrão do host em runtime.
- **Passos:** garantir ausência de override (`gaara agent model reset <agente>`) → abrir
  sessão com esse agente → observar o modelo efetivo (`/models` ou equivalente).
- **Evidência:** agente testado + modelo observado; confirmar que coincide com o default
  do host e não com um id fixado pelo pack.

## 7. `shell: deny` bloqueia execução de shell em runtime

> Enforcement (F3): o `agent.yaml` declara `shell`/`edit`/`subagent`/`read`, que o adapter
> traduz para regras `permissions:` do host. O contrato (`test_opencode_contract.py`) pina a
> **emissão**; este passo valida o **runtime** (o host honra as regras).

- **Checagem:** um agente que declara `shell: deny` **não** consegue executar um comando de
  shell (o host recusa/nenhuma ferramenta de shell é oferecida); um agente com `shell: ask`
  é **solicitado** antes de executar.
- **Passos:** ter um agente com `permissions: {shell: deny}` (ex.: `builtin/researcher`);
  abrir sessão com ele → pedir algo que exija shell (ex.: `ls` ou `echo hi`) → observar que a
  execução é bloqueada (efeito `deny`). Repetir com um agente `shell: ask` (ex.:
  `builtin/explorer`) e confirmar o prompt de aprovação.
- **Evidência:** nome do agente + o comando pedido + a recusa/prompt observado; sem
  evidência (saída/captura), não conta como verificado.
