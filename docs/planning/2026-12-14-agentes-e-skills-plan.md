# Agentes e skills Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Levar as 6 skills restantes à forma dos porteiros (SKILL.md enxuto + `references/`) e dar aos 10 `PROMPT.md` papel afiado, non-goals e contrato de saída.

**Architecture:** Cada skill fina ganha os 5 títulos das porteiros (§1–§5) e roteia para 2 `references/` novas; cada prompt ganha `## Non-goals` e `## Output contract` (profundidade B). Um teste estrutural hermético pina a forma das skills; outro pina o contrato dos prompts. Digests regenerados; env real e landing sincronizados fora do gate.

**Tech Stack:** Python 3.12, pytest, ruff, markdown (skills/prompts), node test para a TUI.

**Spec:** `docs/planning/2026-12-14-agentes-e-skills.md`

## Global Constraints

- Conteúdo do pack em **inglês** (skills e prompts). Docs de planejamento em PT.
- Prompt = quem você é + regras de comportamento + contrato de saída; skill = procedimento + `references/`. **Nada duplicado** entre os dois.
- Os 5 títulos das skills, exatos: `## 1. Scope and limits`, `## 2. Rules`, `## 3. Intent router`, `## 4. Output contract`, `## 5. Action rule`.
- §2 usa `R1 —`, `R2 —`… cada regra com um marcador `Anti-pattern:`.
- Cada skill roteia **só** para references que existem; a linha "caso comum = só o `SKILL.md`" fica no router.
- `description` **idêntica** entre `SKILL.md` (frontmatter) e `skill.yaml` (o teste exige).
- Títulos de prompt novos, exatos: `## Non-goals` e `## Output contract` (além de manter `## Skill` e o bloco "What to do").
- `g-security`, `g-reviewer`, `g-tester`, `g-debugger` (SKILL.md) **não** são editadas. Só o prompt dos agentes correspondentes muda (Lote 3).
- Gate por lote: `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages .venv/bin/python -m pytest -o addopts="" -q` verde; `.venv/bin/ruff check .` e `.venv/bin/ruff format --check .` limpos; `node --test src/gaara/plugin/opencode/agents.test.mjs` 27/27.
- Worktree limpo e `origin/main == HEAD` antes de cada lote; um commit por skill e um por lote de prompt (ou por skill+prompt do agente, conforme abaixo).
- Não tocar no env real dentro das tasks: sync é passo manual pós-aprovação (com backup).

## Review Focus

- **Reference roteada mas ausente / órfã:** se uma reference for citada no router mas o arquivo não existir (ou o inverso), o agente abre um caminho morto em runtime. Pinned por `test_gatekeeper_skills.py::test_references_are_routed_and_exist`.
- **Drift de `description` (`SKILL.md` ≠ `skill.yaml`):** pinned por `test_gatekeeper_skills.py::test_shared_headings_and_frontmatter`.
- **Digest não regenerado após mudar conteúdo:** o env real e o `doctor` acusam drift. Pinned por `test_builtin_digests.py` (que falha com o digest novo até atualizar `builtin-digests.json`).
- **Prompt alterado mas sem as seções novas:** o teste novo `test_agent_prompts.py` falha se faltar `## Skill`/`## Non-goals`/`## Output contract` ou `agent.yaml.description` vazio.
- **Segurança do formato do `security`:** o prompt de `security` deve **deferir** à `g-security` (não definir formato concorrente), para o agente não emitir formato errado. Verificado no Lote 3 (assert textual de que a frase de override continua).

---

### Task 1: Lote 1 — skills `g-explorer`/`g-implementer`/`g-researcher` + prompts `explorer`/`implementer`/`researcher` + teste de prompts

**Files:**
- Modify: `packages/skills/g-explorer/SKILL.md`, `packages/skills/g-explorer/skill.yaml`
- Create: `packages/skills/g-explorer/references/reading-strategy.md`, `packages/skills/g-explorer/references/output-map.md`
- Modify: `packages/skills/g-implementer/SKILL.md`, `packages/skills/g-implementer/skill.yaml`
- Create: `packages/skills/g-implementer/references/diff-minimization.md`, `packages/skills/g-implementer/references/verify-before-done.md`
- Modify: `packages/skills/g-researcher/SKILL.md`, `packages/skills/g-researcher/skill.yaml`
- Create: `packages/skills/g-researcher/references/source-quality.md`, `packages/skills/g-researcher/references/citations.md`
- Modify: `packages/agents/explorer/PROMPT.md`, `packages/agents/implementer/PROMPT.md`, `packages/agents/researcher/PROMPT.md`
- Modify: `tests/integration/test_gatekeeper_skills.py` (adiciona as 6 a `EXPECTED_REFS`; `SKILLS` recebe só as deste lote)
- Create: `tests/integration/test_agent_prompts.py`
- Modify: `packages/builtin-digests.json`

**Interfaces:**
- Consumes: nada de tasks anteriores.
- Produces: os nomes de reference `reading-strategy.md`, `output-map.md`, `diff-minimization.md`, `verify-before-done.md`, `source-quality.md`, `citations.md`; o teste `test_agent_prompts.py` com lista `AGENTS` que cresce por lote; `EXPECTED_REFS` já com as 6 chaves.

- [ ] **Step 1: Estender `EXPECTED_REFS` e `SKILLS` em `tests/integration/test_gatekeeper_skills.py`**

Em `EXPECTED_REFS`, adicionar as 6 chaves (todas de uma vez — só as que estão em `SKILLS` são checadas):

```python
    "g-explorer": ["reading-strategy.md", "output-map.md"],
    "g-implementer": ["diff-minimization.md", "verify-before-done.md"],
    "g-researcher": ["source-quality.md", "citations.md"],
    "g-designer": ["heuristics.md", "accessibility.md"],
    "g-docs-writer": ["structure.md", "accuracy.md"],
    "g-orchestrator": ["decomposition.md", "routing.md"],
```

E trocar a lista `SKILLS` deste lote:

```python
SKILLS = ["g-reviewer", "g-tester", "g-debugger", "g-explorer", "g-implementer", "g-researcher"]
```

- [ ] **Step 2: Rodar o teste para ver falhar (as 3 novas ainda não têm a forma)**

Run: `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages .venv/bin/python -m pytest -o addopts="" -q tests/integration/test_gatekeeper_skills.py`
Expected: FAIL — `g-explorer: missing heading '## 1. Scope and limits'` (e as references ausentes).

- [ ] **Step 3: Criar `tests/integration/test_agent_prompts.py`**

```python
"""Agent prompts: role + skill preamble + output contract + non-goals."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
AGENTS_DIR = ROOT / "packages" / "agents"

AGENTS = ["explorer", "implementer", "researcher"]

REQUIRED_SECTIONS = ("## Skill", "## Non-goals", "## Output contract")


def test_agent_prompts_shape() -> None:
    for agent in AGENTS:
        d = AGENTS_DIR / agent
        text = (d / "PROMPT.md").read_text(encoding="utf-8")
        assert text.startswith("# "), f"{agent}: PROMPT.md has no H1 title"
        for section in REQUIRED_SECTIONS:
            assert section in text, f"{agent}: PROMPT.md missing {section!r}"
        manifest = yaml.safe_load((d / "agent.yaml").read_text(encoding="utf-8"))
        assert manifest.get("description"), f"{agent}: agent.yaml description empty"
```

- [ ] **Step 4: Rodar o novo teste para ver falhar**

Run: `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages .venv/bin/python -m pytest -o addopts="" -q tests/integration/test_agent_prompts.py`
Expected: FAIL — `explorer: PROMPT.md missing '## Non-goals'`.

- [ ] **Step 5: Reescrever cada SKILL.md do lote**

Para `g-explorer`, `g-implementer`, `g-researcher`: manter o frontmatter (`name`/`description`), trocar as `description` por uma versão com gatilhos e **copiar a mesma string** para `skill.yaml`. Estruturar o corpo nos 5 títulos, com §2 em `R1 —`… e `Anti-pattern:` em cada regra, e §3 com a tabela de router (as 2 references do lote + a linha "caso comum = só este arquivo"). Conteúdo (cobertura): ver a tabela "Reference coverage" do design doc — `g-explorer` (reading-strategy, output-map), `g-implementer` (diff-minimization, verify-before-done), `g-researcher` (source-quality, citations).

- [ ] **Step 6: Criar as 6 references do lote**

Um arquivo `.md` por reference listada em `EXPECTED_REFS` do lote, ~45–70 linhas, com exemplos concretos, sem repetir o `SKILL.md` nem a reference irmã. Terminar cada arquivo com newline.

- [ ] **Step 7: Ajustar os 3 prompts (profundidade B)**

Em `packages/agents/{explorer,implementer,researcher}/PROMPT.md`: manter H1, preâmbulo `## Skill` e o "What to do"; adicionar `## Non-goals` (o que **não** é papel — ver tabela "Contrato dos prompts" do design doc) e `## Output contract` (a forma curta do que o agente devolve, **apontando** para a §4 da skill, sem repetir o detalhe). Afinar `Rules` com o anti-padrão do papel e "pergunte em vez de chutar".

- [ ] **Step 8: Rodar os testes estruturais para ver passar**

Run: `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages .venv/bin/python -m pytest -o addopts="" -q tests/integration/test_gatekeeper_skills.py tests/integration/test_agent_prompts.py`
Expected: PASS (6 testes de gatekeeper referentes às skills do lote + 1 de prompts).

- [ ] **Step 9: Regenerar digests dos 6 componentes do lote**

Run: `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages .venv/bin/python -m pytest -o addopts="" -q tests/integration/test_builtin_digests.py`
A falha imprime `component: <novo> != <antigo>`. Atualizar em `packages/builtin-digests.json` as chaves `builtin/g-explorer`, `builtin/g-implementer`, `builtin/g-researcher`, `builtin/explorer`, `builtin/implementer`, `builtin/researcher`. Rerodar até verde.

- [ ] **Step 10: Gate completo do lote**

Run: `.venv/bin/python -m pytest -o addopts="" -q && .venv/bin/ruff check . && .venv/bin/ruff format --check . && node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: pytest all passed; `All checks passed!`; `N files already formatted`; node `# pass 27`.

- [ ] **Step 11: Commit (um por skill + um para os prompts/teste/digests)**

```bash
git add packages/skills/g-explorer packages/builtin-digests.json
git commit -m "feat(skills): gatekeeper shape for g-explorer + references"
git add packages/skills/g-implementer packages/builtin-digests.json
git commit -m "feat(skills): gatekeeper shape for g-implementer + references"
git add packages/skills/g-researcher packages/builtin-digests.json
git commit -m "feat(skills): gatekeeper shape for g-researcher + references"
git add packages/agents/explorer packages/agents/implementer packages/agents/researcher tests/integration packages/builtin-digests.json
git commit -m "feat(agents): output contract and non-goals for explorer/implementer/researcher"
```

---

### Task 2: Lote 2 — skills `g-designer`/`g-docs-writer` + prompts `designer`/`docs-writer`

**Files:**
- Modify: `packages/skills/g-designer/SKILL.md`, `packages/skills/g-designer/skill.yaml`
- Create: `packages/skills/g-designer/references/heuristics.md`, `packages/skills/g-designer/references/accessibility.md`
- Modify: `packages/skills/g-docs-writer/SKILL.md`, `packages/skills/g-docs-writer/skill.yaml`
- Create: `packages/skills/g-docs-writer/references/structure.md`, `packages/skills/g-docs-writer/references/accuracy.md`
- Modify: `packages/agents/designer/PROMPT.md`, `packages/agents/docs-writer/PROMPT.md`
- Modify: `tests/integration/test_gatekeeper_skills.py` (`SKILLS` += designer, docs-writer)
- Modify: `tests/integration/test_agent_prompts.py` (`AGENTS` += designer, docs-writer)
- Modify: `packages/builtin-digests.json`

**Interfaces:**
- Consumes: o padrão de forma e o arquivo `test_agent_prompts.py` criados na Task 1.
- Produces: references `heuristics.md`, `accessibility.md`, `structure.md`, `accuracy.md`; `SKILLS`/`AGENTS` com 2 entradas a mais.

- [ ] **Step 1: Estender `SKILLS` e `AGENTS`**

`tests/integration/test_gatekeeper_skills.py`: `SKILLS += ["g-designer", "g-docs-writer"]`.
`tests/integration/test_agent_prompts.py`: `AGENTS += ["designer", "docs-writer"]`.

- [ ] **Step 2: Rodar para ver falhar**

Run: `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages .venv/bin/python -m pytest -o addopts="" -q tests/integration/test_gatekeeper_skills.py tests/integration/test_agent_prompts.py`
Expected: FAIL nas 2 skills novas e nos 2 prompts novos.

- [ ] **Step 3: Reescrever `g-designer` e `g-docs-writer` (5 títulos + router + description igual em `skill.yaml`)**

Cobertura: `g-designer` → `heuristics.md` (Nielsen, hierarquia/layout, escala tipográfica, estados), `accessibility.md` (WCAG: contraste, foco, teclado, labels, alt, alvo de toque); `g-docs-writer` → `structure.md` (Diátaxis, anatomia de README), `accuracy.md` (ancorar no código, validar exemplos, changelog honesto).

- [ ] **Step 4: Criar as 4 references do lote** (~45–70 linhas, exemplos concretos, newline final).

- [ ] **Step 5: Ajustar os prompts `designer` e `docs-writer` (profundidade B)** — `## Non-goals` + `## Output contract` conforme a tabela do design doc.

- [ ] **Step 6: Rodar os estruturais**

Run: `GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages .venv/bin/python -m pytest -o addopts="" -q tests/integration/test_gatekeeper_skills.py tests/integration/test_agent_prompts.py`
Expected: PASS.

- [ ] **Step 7: Regenerar digests** (`builtin/g-designer`, `builtin/g-docs-writer`, `builtin/designer`, `builtin/docs-writer`) até `test_builtin_digests.py` verde.

- [ ] **Step 8: Gate completo + commit**

Run: `.venv/bin/python -m pytest -o addopts="" -q && .venv/bin/ruff check . && .venv/bin/ruff format --check . && node --test src/gaara/plugin/opencode/agents.test.mjs`

```bash
git add packages/skills/g-designer packages/builtin-digests.json
git commit -m "feat(skills): gatekeeper shape for g-designer + references"
git add packages/skills/g-docs-writer packages/builtin-digests.json
git commit -m "feat(skills): gatekeeper shape for g-docs-writer + references"
git add packages/agents/designer packages/agents/docs-writer tests/integration packages/builtin-digests.json
git commit -m "feat(agents): output contract and non-goals for designer/docs-writer"
```

---

### Task 3: Lote 3 — skill `g-orchestrator` + prompts `orchestrator`/`reviewer`/`tester`/`debugger`/`security` + `docs/USAGE.md`

**Files:**
- Modify: `packages/skills/g-orchestrator/SKILL.md`, `packages/skills/g-orchestrator/skill.yaml`
- Create: `packages/skills/g-orchestrator/references/decomposition.md`, `packages/skills/g-orchestrator/references/routing.md`
- Modify: `packages/agents/{orchestrator,reviewer,tester,debugger,security}/PROMPT.md`
- Modify: `tests/integration/test_gatekeeper_skills.py` (`SKILLS += ["g-orchestrator"]`)
- Modify: `tests/integration/test_agent_prompts.py` (`AGENTS += ["orchestrator","reviewer","tester","debugger","security"]`)
- Modify: `docs/USAGE.md`
- Modify: `packages/builtin-digests.json`

**Interfaces:**
- Consumes: o padrão criado nas Tasks 1–2.
- Produces: references `decomposition.md`, `routing.md`; `SKILLS` com 6 do total, `AGENTS` com os 10.

- [ ] **Step 1: Estender `SKILLS` (+g-orchestrator) e `AGENTS` (+os 5 restantes)** e rodar para ver falhar.

- [ ] **Step 2: Reescrever `g-orchestrator` (5 títulos + router) — leve.** Cobertura: `decomposition.md` (reafirmar→decompor→delegar 1 por vez→verificar), `routing.md` (qual especialista para quê; quando NÃO delegar; perguntar em vez de chutar). Description igual em `skill.yaml`.

- [ ] **Step 3: Criar `decomposition.md` e `routing.md`** (~45–70 linhas).

- [ ] **Step 4: Ajustar os 5 prompts (profundidade B).**

Para `orchestrator`, `reviewer`, `tester`, `debugger`: `## Non-goals` + `## Output contract` conforme a tabela do design doc.
Para `security`: adicionar `## Non-goals` + `## Output contract`, mas o contrato **defere** à `g-security` — manter a frase de override existente e registrar só o papel + a regra anti-achatamento. Não introduzir formato concorrente.

- [ ] **Step 5: Atualizar `docs/USAGE.md`** — a nota que cita só as 3 gatekeeper como donas de `references/` passa a cobrir as 6 (ou vira "cada skill ships `references/` opened on demand").

- [ ] **Step 6: Rodar os estruturais** (skills + prompts) → PASS.

- [ ] **Step 7: Regenerar digests** (`builtin/g-orchestrator`, `builtin/orchestrator`, `builtin/reviewer`, `builtin/tester`, `builtin/debugger`, `builtin/security`) até verde.

- [ ] **Step 8: Gate completo + commit**

Run: `.venv/bin/python -m pytest -o addopts="" -q && .venv/bin/ruff check . && .venv/bin/ruff format --check . && node --test src/gaara/plugin/opencode/agents.test.mjs`

```bash
git add packages/skills/g-orchestrator packages/builtin-digests.json
git commit -m "feat(skills): gatekeeper shape for g-orchestrator + references"
git add packages/agents/orchestrator packages/agents/reviewer packages/agents/tester packages/agents/debugger packages/agents/security tests/integration docs/USAGE.md packages/builtin-digests.json
git commit -m "feat(agents): output contract and non-goals for the remaining five agents"
```

---

### Task 4: Publicar — push, sync do env real e landing

**Files:**
- Modify (env real, fora do repo): `~/.config/opencode/{agents,skills}`, `~/.local/state/gaara`
- Modify (repo irmão): `/home/matheus/gaara-landing/src/data.js` (via agente `gaara-landing`)

**Interfaces:**
- Consumes: os 3 lotes commitados.
- Produces: `origin/main` avançado, env real em `doctor` 100/0, landing com as descrições/refs novas.

- [ ] **Step 1: Verificar e push** — `git rev-list --left-right --count origin/main...HEAD` deve dar `0 <N>`; `git push origin main`.

- [ ] **Step 2: Backup do env real**

```bash
BK=/tmp/opencode/gaara-real-backup-$(date +%Y%m%dT%H%M%S); mkdir -p "$BK"
cp -r ~/.config/gaara "$BK/gaara"; cp -r ~/.config/opencode/skills "$BK/skills"
cp -r ~/.config/opencode/agents "$BK/agents"; cp -r ~/.local/state/gaara "$BK/state"
echo "backup: $BK"
```

- [ ] **Step 3: Refresh/enable/install das 6 skills + install dos agentes mudados**

```bash
export GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages
for s in g-explorer g-implementer g-researcher g-designer g-docs-writer g-orchestrator; do
  gaara skill refresh builtin/$s; gaara skill enable builtin/$s --yes
done
gaara install --host opencode
```

- [ ] **Step 4: Verificar env real** — `gaara doctor` deve fechar `saúde: 100/100 · 0 problemas`; `gaara validate` rc 0; conferir que as 6 skills têm 2 refs no host.

- [ ] **Step 5: Sincronizar a landing** — despachar o agente `gaara-landing` (via `maestri ask`) para refletir descrições/refs dos 6 agentes+skills no `src/data.js`, rodar `npm run build`, commit+push. Confirmar no repo (`origin/main == HEAD`, build rc 0).

## Self-Review

- **Spec coverage:** os 2 eixos (6 skills, 10 prompts) → Tasks 1–3; testes estruturais → Tasks 1–3; digests/env/landing → Tasks 1–4; `docs/USAGE.md` → Task 3. Coberto.
- **Step scan:** cada step é uma ação com resultado checável; os corpos de regra/reference/prompt são do builder (o plano dá cobertura, headings exatos e contrato).
- **Type consistency:** `EXPECTED_REFS` usa os mesmos nomes de arquivo que o router exige; `SKILLS`/`AGENTS` crescem por lote; não há assinaturas de código a casar.
- **Review Focus:** os 5 modos de falha têm teste dono (`test_references_are_routed_and_exist`, `test_shared_headings_and_frontmatter`, `test_builtin_digests`, `test_agent_prompts`, checagem textual do override do `security`).
- **Proportion:** plano ≈ tamanho do design doc; sem transcrição de corpo de arquivo.
