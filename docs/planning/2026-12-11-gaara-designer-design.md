# Designer (UI/UX) agent + external ui-ux-pro-max skill — design (2026-12-11)

## Intent

Adicionar um agente **Designer** (UI/UX) ao pack (que hoje não tem) e aplicar a ele a skill
externa `ui-ux-pro-max` (MIT), importada como skill **local** no ambiente do usuário.

## Escopo

1. **Novo agente** `packages/agents/designer/{agent.yaml,PROMPT.md}`
   - `mode: subagent`, `model: 9router/Orquestrador`, `tags: [ui-ux, design-system,
     accessibility, frontend]`, `accepted_skill_tags` idem, `capabilities: [read, shell]`,
     `permissions: {shell: ask, network: deny}`.
2. `packages/agents/orchestrator/agent.yaml`: adicionar `builtin/designer` a `routing.delegates_to`.
3. **Wiring do pack**: `packages/profiles/starter.yaml` (designer habilitado, sem skill
   builtin), `packages/builtin-digests.json` (14→15),
   `tests/integration/test_builtin_digests.py` (EXPECTED_IDS),
   `tests/integration/test_starter_pack.py` (8 agentes).
4. **Skill local** (ambiente do usuário, fora do repo):
   - copiar `.claude/skills/ui-ux-pro-max` (do repo externo, 89 arquivos, MIT) para
     `~/gaara-skills/ui-ux-pro-max`, adicionar `skill.yaml` (`local/ui-ux-pro-max`,
     tags `[ui-ux, design-system, accessibility, frontend]`, entrypoint SKILL.md).
   - `gaara skill add ~/gaara-skills/ui-ux-pro-max --agent designer --apply --yes`
     (importa + atribui + habilita [aprova findings] + instala).
5. Docs: README/ROADMAP (7→8 agentes; skill externa é local, não bundled).

## Decisões (aprovadas no chat)

- Designer **projeta + implementa** UI (`read + shell`).
- Skill externa aplicada ao designer.
- Integração: **designer builtin + skill local** (repo fica leve; terceiro no ambiente do usuário).

## Notas técnicas

- `ui-ux-pro-max`: 3.9 MB / 89 arquivos (dentro dos limites §4.2: 500 files / 26 MB / 5 MB
  por arquivo). `SKILL.md` + `scripts/` + `data/` (CSV) + `references/`.
- Scanner GAARA: **237 findings `medium` (SEC-SEC-001)**, decisão `approval_required` —
  falso positivo em colunas de `data/*.csv` ("key"/"api"); aprovável com `--yes`.
- Adapter inalterado.
- Por ser `local/`, a skill **não** entra no `packages/builtin-digests.json` nem no
  `starter.yaml` (que só referencia `builtin/*`).

## Não-objetivos

- Vendorar a skill no repo (decidido: local).
- Os outros 5 skills do repo externo (design, slides, brand, banner, ui-styling).

## Riscos

- Findings de falso positivo exigem aprovação no enable (feito com `--yes`).
- A skill usa `scripts/search.py`; funciona a partir da cópia instalada (scripts+data juntos).
- Habilitação mexe no profile/host reais — feito após confirmar.