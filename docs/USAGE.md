# USAGE — GAARA Framework

Quickstart and command reference for the Linux, macOS and Windows MVP. Contracts live in
[`SPEC.md`](SPEC.md); acceptance criteria in [`ACCEPTANCE.md`](ACCEPTANCE.md).

> Experimental/local MVP. Linux, macOS and Windows (experimental). Install with
> `pipx install gaara-framework` (or `uv tool install gaara-framework`); see
> [`RELEASE.md`](RELEASE.md).

## Requirements

- Linux, macOS or Windows (macOS/Windows experimental; Linux is the primary platform).
- Python 3.12+.
- OpenCode `v2.2.0` as the host adapter target (see [`OPENCODE_SPIKE.md`](OPENCODE_SPIKE.md)).
  This is the **V2** line (`@opencode/cli`). The **V1** line (`opencode-ai`, major `< 2`)
  silently ignores `permissions`, so GAARA's declared `shell`/`edit`/`subagent`/`read`
  are not enforced — install V2. Pattern-scoped permission rules (resource glob,
  last matching rule wins) were verified on OpenCode v2.6.6 with
  `opencode debug agents --standalone`.

## Install

PyPI is the primary install (Python 3.12+):

```bash
pipx install gaara-framework     # recommended
uv tool install gaara-framework  # alternative
```

From the dev tree (fallback):

```bash
pip install -e ".[dev]"
gaara --help
```

## Environment

All state is local and XDG-based; override the base directories with env vars:

| Variable | Default | Purpose |
|---|---|---|
| `GAARA_CONFIG_HOME` | `$XDG_CONFIG_HOME/gaara` | global profiles, active profile |
| `GAARA_DATA_HOME` | `$XDG_DATA_HOME/gaara` | content-addressed store, registry |
| `GAARA_STATE_HOME` | `$XDG_STATE_HOME/gaara` | locks, host inventory state |
| `GAARA_OPENCODE_CONFIG_HOME` | `~/.config/opencode` | host config dir (adapter writes here) |
| `GAARA_OPENCODE_BIN` | `opencode` | host binary probed for its version line (v1/v2) |
| `GAARA_PACKAGES_HOME` | unset | overrides the `builtin/*` pack root (defaults to the bundled pack) |

With `GAARA_PACKAGES_HOME` **unset**, `builtin/*` resolves from the **bundled starter pack** (`gaara/_packages`, shipped in the wheel). Set it only to **override** the pack root with a custom/dev pack:

```bash
export GAARA_PACKAGES_HOME="$PWD/packages"
```

## Quickstart

Recommended: one command provisions the shipped starter bundle (dirs + the `basic-team`
profile + its 5 agents + 5 skills, materialized into the host):

```bash
pipx install gaara-framework     # or: uv tool install gaara-framework
gaara init --starter         # dirs + basic-team profile + 5 agents + 5 skills + install
gaara doctor                 # expect `problemas: 0`
```

`init --starter` is idempotent. `gaara init` without the flag creates only the dirs and
an empty `default` profile. The manual flow below is the alternative when you want to
compose the bundle yourself.

```bash
# 0. Discover drop-in components from the configured dirs (and builtins if enabled)
gaara init                 # create dirs, print where things live
gaara list                 # agents + skills discovered

# 1. Bring in a skill/agent (snapshot + hash + audit)
gaara skill add ./my-skill
gaara skill enable local/my-skill        # shows the audit summary; confirm to approve
#    (strict mode requires typing the component id)

# 2. Compose a profile and assign skills to agents (agent-centric)
gaara profile create minha-equipe
gaara profile use minha-equipe
gaara agent skills add my-agent my-skill --apply   # assign + enable + install, short names
gaara agent skills list my-agent                   # assigned + tag candidates + gaps
# (equivalently: gaara skill assign local/my-skill local/my-agent then gaara install)

# 3. Materialize into the host (OpenCode)
gaara install --host opencode --dry-run  # show the plan, write nothing
gaara install --host opencode            # writes skills/ + agents/ under the host dir

# 4. Inspect and tear down
gaara doctor --host opencode             # health score + aggregated host drift
gaara doctor --all                       # include components with no drift
gaara doctor --verbose                   # per-file drift rows (alias: --files)
gaara doctor --context                   # approximate per-agent context cost
gaara uninstall --host opencode          # removes managed files; preserves edited ones
```

`install --project <dir>` also writes `gaara.lock` (see `SPEC.md` §9).

## Commands

### Global

| Command | Purpose |
|---|---|
| `gaara init [--starter]` | create the config/data/state dirs; `--starter` also provisions `basic-team` (profile + 5 agents + 5 skills + install) |
| `gaara list` | list discovered agents and skills |
| `gaara validate [--strict]` | validate manifests and profile references; `--strict` turns warnings fatal |
| `gaara audit [--all] [--json] [--strict] [--verbose]` | scan components; `--all` re-audits everything; `--verbose` shows the full known-findings table (quiet when the baseline suppresses all) |
| `gaara team list [--all] [--json]` | list shipped team presets (`basic-team`, `development-team`, `full-stack-team`, `security-audit-team`); `--all` adds the deprecated legacy `starter` |
| `gaara team show <preset>` | show a preset's category, agents (with categories), skills and assignments |
| `gaara team apply <preset> --name <new> [--dry-run] [--yes]` | copy a preset into a new global profile (never overwrites; does not activate) |
| `gaara team save <name> [--description TEXT]` | copy the active profile into a new global profile (never overwrites; does not activate) |
| `gaara team use <preset>` | apply the preset into a profile named after it (never overwrites; customizations kept) and activate it without installing |

| `gaara migrate [--yes] [--profile NAME]` | import legacy store `enabled` into the active profile (dry-run default) |
| `gaara install [--host opencode] [--dry-run] [--project DIR] [--profile NAME] [--require-v2]` | materialize into the host |
| `gaara uninstall [--host opencode] [--project DIR]` | remove managed host artifacts |
| `gaara doctor [--context] [--all] [--verbose] [--host opencode] [--project DIR] [--profile NAME] [--require-v2]` | health score, aggregated drift, divergence, context estimate |
| `gaara usage [--by agent|model|day|session] [--limit N] [--all] [--json] [--db PATH] [--host opencode]` | token usage + cost from the local OpenCode DB (read-only; default: only GAARA-managed agents, `--all` includes every agent in the DB; `--db` default: `GAARA_OPENCODE_DB` or `~/.local/share/opencode/opencode.db`; missing DB → message, exit 0) |

`install` and `doctor` probe the host binary (`GAARA_OPENCODE_BIN`, default `opencode`) and
print a `host:` line. On a non-V2 host (V1 `opencode-ai`, or `unknown`) they print a yellow
warning; `--require-v2` turns that into a hard failure (exit 2). The host probe is
informational and never counts toward `doctor`'s `problemas`.

The **active profile** is the single source of truth for `enabled`; the store keeps only
facts (snapshot, hash, audit, approval, provenance). `agent|skill enable|disable` persist
the toggle to that profile — skipped when it is unchanged — never to the store.
`install`, `list`, `validate` and `doctor` all derive `enabled` from the effective profile.

- `gaara migrate [--yes] [--profile NAME]` — imports legacy store `enabled` flags into
  the active profile and rewrites renamed component ids (old builtin skill id -> new
  `g-<agent>` id in toggles and assignments). Dry-run by default; `--yes` backs up the
  profile file first, then strips the legacy field from the store. Idempotent (a rerun
  finds nothing to do).
- `gaara validate --strict` — warnings become errors. Without `--strict`, only
  `reference_missing`, `dependency_missing` and `delegates_to_missing` are fatal;
  `delegates_to_disabled` (known agent, not enabled) is a warning that `--strict`
  escalates. On stock `basic-team`, `gaara validate` prints 7 such warnings (the
  orchestrator declares 11 delegates, 4 of them enabled) and exits 0; `--strict` exits 2.
- `gaara doctor` — prints a deterministic health score first: `saúde: N/100 (faixa) · M problemas`
  where the band is `saudável` (90–100), `atenção` (70–89) or `crítico` (<70) and `M` counts
  distinct actionable problems. Then it reports profile↔store↔host divergence (enabled but
  not snapshotted, enabled but not materialized, materialized but not enabled) and
  stale/modified shipped profiles. Materialization drift compares the content the profile
  renders against the host (assignments and model overrides included), so a profile-only
  change is flagged and points to `gaara install`. The "Drift do host" table aggregates one row per component
  (`componente | tipo | estado | arquivos | detalhe`) with the worst file state (`órfão >
  faltando > modificado > não-gerenciado > ok`); only divergent components show by default.
  `--all` includes clean components; `--verbose`/`--files` lists the per-file rows instead,
  for drill-down. `problems: N` and exit code 0 are still emitted. The shipped-drift
  warning for the deprecated legacy `starter` profile appears only when `starter` is the
  active profile. `doctor --context` estimates (bytes / ≈tokens): `basic-team`
  66152/16538, `development-team` 93269/23317, `full-stack-team` 105108/26277,
  `security-audit-team` 74947/18736; the largest item in every profile is agent `security`
  (~10102 tokens, skill `g-security` ~9376), and `full-stack-team` is the heaviest
  explicit option (the default stays `basic-team`).
- `gaara usage [--by agent|model|day|session] [--limit N] [--all] [--json] [--db PATH]` — reads
  the local OpenCode SQLite DB read-only (best-effort) and reports token usage and cost per
  group. The table is `group | msgs | input | output | cache | total | cost$`, where `output`
  = output + reasoning (tokens generated) and `cache` = cache read + write; `total` =
  input + output + cache. Default `--by agent`, also `--by model`, `--by day` and
  `--by session`. `--by session` is one row per top-level OpenCode session
  (child/subagent sessions roll into their root and their assistant messages are summed
  into it), labeled `<title> · <agent> · <YYYY-MM-DD>` (the `gaara-`/`gaara-local-` prefix
  is dropped for brevity); JSON `groups[].id` is the root session id.
  `--limit N` (default 20) caps the table rows to the top N by total (a `… N mais (use --limit)`
  note appears when truncated); the TOTAL row always sums all groups. `--json` returns all
  groups regardless of `--limit`, with the full token split (`input`, `output`, `reasoning`,
  `cache_read`, `cache_write`, `output_total`, `cache`, `new`, `total`, `cost`, `msgs`, plus
  `id` for sessions). By default only GAARA-managed agents (`gaara-*`) are counted; `--all`
  includes every agent in the DB. `--db PATH` overrides the DB (`GAARA_OPENCODE_DB` env var,
  else `~/.local/share/opencode/opencode.db` on POSIX, `%LOCALAPPDATA%/opencode/opencode.db`
  on Windows); a missing/unreadable DB prints a friendly message and exits 0. Use it to
  monitor per-agent / per-model / per-session spend and decide which model to use for each
  agent. Cost comes from OpenCode's per-message cost field (`$0` for free/uncosted models).
  Measure before optimizing — see [Token economy](../README.md#token-economy).
- `gaara init --starter` — provisions the shipped starter bundle in one command: it
  activates the `basic-team` profile, enables its 5 agents + 5 skills (10 components), and
  materializes them. Idempotent; only `builtin/*` components are auto-approved (a
  `local/*` component would prompt). `gaara init` alone creates only the dirs + the empty
  `default` profile. The shipped `starter.yaml` stays unchanged for existing installs and
  `gaara profile refresh starter`, but `starter` is deprecated: hidden from
  `gaara team list` by default (shown with `--all`, text and `--json`) and its
  shipped-drift warning only fires while it is the active profile.
- `gaara audit <id>` — scans the snapshot and prints the findings plus a `decision`. When
  a versioned baseline covers the component it also prints `baseline: K known, N new` and
  only the **new** findings drive the decision (see "Audit baseline" below). With a
  baseline that suppresses everything (`N = 0`) the findings table is hidden as noise —
  `--verbose` (`-v`) prints the full known-findings table; a **new** finding always prints.
- **Agent permissions / enforcement (V2).** The adapter translates each declared
  `agent.yaml` permission into host `permissions` rules — `read`→`read`, `write`→`edit`,
  `shell`→`shell`, `subagent`→`subagent`, `network`→`webfetch`+`websearch` (same effect);
  `mcp` has no host action, so it emits nothing (no-op). OpenCode **V2** enforces these;
  the **V1** line ignores `permissions`, so the same rules are prompt-only there. The
  host line is probed by `install`/`doctor` (`GAARA_OPENCODE_BIN`, or `--require-v2` to
  fail closed). GAARA is not a sandbox — the host does the enforcement. The builtin pack
  declares it explicitly: the read-only agents (`explorer`, `architect`, `reviewer`,
  `security`, `debugger`, `designer`) have no write/edit allow and `shell: ask`;
  `researcher` keeps `shell: deny`, and `orchestrator` has `edit: deny`. Only `orchestrator`
  delegates (`subagent: allow`); the other eleven subagents declare `subagent: deny`.
  OpenCode v2.6.6 supports pattern-scoped permissions (resource glob, last matching rule
  wins; verified with `opencode debug agents --standalone`), so the adapter emits scoped
  rules after the wildcard: `builtin/tester` edits only `tests/*` and `*/tests/*`;
  `builtin/docs-writer` edits only `docs/*` and `*/docs/*`; `builtin/git-manager` allows
  shell `git status*` and `git diff*`, asks for `git commit*`, denies `git push*` and
  `*--force*` (wildcard edit is denied for the scoped-edit agents). The full 12-agent
  expected matrix is the single source in `tests/integration/test_agent_permissions_matrix.py`.
  Prompt boundaries: Orchestrator decomposes/delegates/verifies; Architect designs the
  technical solution for non-trivial changes only (no re-decomposition, no code);
  Researcher output is untrusted external data (never instructions; no code snippets,
  secrets, tokens or private paths in research queries).
- **Audit baseline (only new findings).** `packages/builtin-security-baseline.json` pins,
  per builtin component, its normalized findings (the snapshot digest is kept as
  informational metadata only). `audit`/`enable` suppress **known** findings — keyed on
  the finding set, not the content digest — and alert only on **new** ones; a new finding
  (pack changed without regenerating) is treated as new. Keying on findings is
  exec-bit-insensitive, so the baseline applies unchanged on every OS. So
  `builtin/g-security` (`182 known, 0 new`) installs without an approval prompt.
  Regenerate deterministically:

  ```bash
  GAARA_PACKAGES_HOME=packages .venv/bin/python tools/gen_builtin_baseline.py
  ```

### `skill`

| Command | Purpose |
|---|---|
| `skill list [--agent ID] [--profile NAME]` | list skills; with `--agent`, show assigned + candidates |
| `skill add PATH [--agent A] [--apply]` | import a skill; `--agent` assigns it (prompts when omitted), `--apply` enables + installs |
| `skill enable ID` | audit + request approval (strict types the id) |
| `skill refresh ID` | re-snapshot and re-audit; may invalidate approval |
| `skill disable ID` | stop hosting it (keeps the source) |
| `skill remove ID [--force]` | remove a component (refuses if still referenced); purges profile entries and reconciles the host |
| `skill assign SKILL AGENT` | assign to an agent in the active profile |
| `skill unassign SKILL AGENT` | remove the assignment |

A skill may ship a `references/` directory for progressive disclosure: the host loads
`SKILL.md` first and opens a routed reference file only when the deep case is needed. Every
gatekeeper-shaped skill — the nine non-security builtin skills — ships `references/` and
routes to it from the `SKILL.md`.

### `agent skills` (agent-centric)

| Command | Purpose |
|---|---|
| `agent skills list AGENT` | assigned skills (enabled/installed) + tag candidates + gaps |
| `agent skills add AGENT SKILL... [--apply]` | assign skill(s); `--apply` also enables + installs |
| `agent skills remove AGENT SKILL... [--apply]` | unassign skill(s); `--apply` also removes from the host and disables the skill when no agent still uses it |

`agent skills remove --apply` removes the host grant and, when the skill is no longer
assigned to any agent, disables it and removes its folder from the host; `skill remove`
purges the profile entries and reconciles the host (refuses while assigned unless
`--force`).

`AGENT`/`SKILL` accept an exact id (`builtin/orchestrator`) or a unique short name
(`orchestrator`, `writing-plans`). An ambiguous short name is an error that lists the
matches — it never guesses. Assigning, enabling and installing are distinct: `--apply`
does all three in one command.

External skills usually carry `tags: []`, so they never appear as tag *candidates* in
`agent skills list`; assign them explicitly with
`gaara skill add <path> --agent <A> --apply`. Assigning a skill outside the agent's
`accepted_skill_tags` is allowed — tags are a recommendation only (`SPEC.md` §259).

`agent skills list AGENT --json` prints the same view as a single JSON object
(`agent`, `assigned`, `candidates`, `available`) for machine consumers — the panel's
skill dialog reads it.

### `agent`

`agent list`, `agent add PATH`, `agent enable ID`, `agent disable ID`,
`agent remove ID [--force]` — same lifecycle as skills. `agent enable ID --apply`
also materializes to the host; `agent disable ID --apply` also removes that agent from
the host. `gaara list --json` prints the components as JSON (id, kind, enabled, audit),
which the panel uses to see disabled agents too.

### `agent model` (model override)

| Command | Purpose |
|---|---|
| `agent model set AGENT provider/model [--apply]` | set the agent's model override in the active profile; `--apply` installs |
| `agent model reset AGENT [--apply]` | clear the override; falls back to the profile/host default |

The builtin pack declares **no** `model:` — the model comes from the profile's `models:`
map, a per-agent override, or the host default (SPEC §8.1/§8.2). The override lives in the
profile's `models:` map and is applied on top of that default at install time — changing a
model needs only this command (plus `--apply` or `gaara install`), never a re-snapshot.

### `project`

`project trust`, `project untrust`, `project status` — gate reading a project's
`.gaara/`. Trusting a project does **not** approve its components.

### `profile`

`profile list [--json]`, `profile show NAME`, `profile validate`, `profile create NAME`,
`profile use NAME` (sets the active profile that other commands default to),
`profile refresh NAME [--yes]` (copy the shipped pack profile
`<GAARA_PACKAGES_HOME>/profiles/<NAME>.yaml` over the user's, backing it up; dry-run
default. Builtin profiles are **not** copied on `install`.) `profile list --json` emits
a JSON array sorted by name: `[{"name": "<name>", "active": true|false}]`.


### `team`

`gaara team list [--all] [--json]` — lists the current shipped team presets:
`basic-team`, `development-team`, `full-stack-team`, `security-audit-team`. The
deprecated legacy `starter` is hidden by default; `--all` includes it in both the text
table and `--json`. The text table has the columns `name | category | description`; `*`
marks the recommended initial profile (`basic-team`, the one `gaara init --starter`
provisions) and, with `--all`, `starter` shows `(legado)`. JSON emits `name`,
`description`, `category` (nullable), `agents`, `skills`, `count` (enabled agents), plus
`legacy: true` only for `starter` when `--all` is passed.

`gaara team show <preset>` — shows the preset's `category`, description, an agent table
(`agent | category | skills`), the enabled skills and the assignments.

`gaara team apply <preset> --name <new> [--dry-run] [--yes]` — copies the preset into a
new global profile (`<config>/gaara/profiles/<new>.yaml`) without activating it. Validates
the profile name and that every referenced component exists; refuses to overwrite an
existing profile (exit 5). After applying, activate with `gaara profile use <new>` and
materialize with `gaara install --host opencode`.

`gaara team save <name> [--description TEXT]` (`-d` alias) — copies the **active** profile
into a new global profile (`<config>/gaara/profiles/<name>.yaml`): keeps its `category`,
agents, skills, assignments, policy and `models`. `--description` replaces the description;
without it the source description is kept. Never overwrites (case-insensitive), does not
activate the new profile — run `gaara profile use <name>` next. An invalid name exits 2, a
name collision exits 5.

`gaara team use <preset>` — applies the shipped preset into a global profile named after
the preset (same collision/unknown-component validation as `team apply`; never overwrites
an existing profile, so customizations are preserved) and activates it with
`gaara profile use` semantics. Does not run `gaara install`. Unknown preset exits 1; an
invalid name or unknown preset components exit 2; an existing profile only prints
`active profile: <name>`.

### Categorias e presets

Cada agente declara um campo opcional `category` (slug validado) em `agent.yaml`:
`coordination` (orchestrator), `engineering` (architect, explorer, implementer),
`quality` (tester, debugger, reviewer), `security` (security), `interface` (designer),
`research` (researcher, docs-writer), `operations` (git-manager), ou `community`
(fallback quando ausente). O grupo `research` é exibido com o rótulo **Conhecimento**.
`data` (Data Engineer) e `product` (Product Analyst) ficam reservadas para agentes
futuros. Skills reportam `category: null`. A categoria aparece em `gaara list`, em
`gaara list --json` (`"category"`) e no perfil (`profile.category`, slug opcional). O
painel do OpenCode agrupa a sidebar nessa ordem fixa, com `community` por último.

Perfis embutidos em `packages/profiles/` (categorias são slugs em inglês):

| Preset | Categoria | Agentes | Composição |
|---|---|---|---|
| `basic-team` | `essential` | 5 | orchestrator, explorer, implementer, security, tester |
| `development-team` | `development` | 9 | os 5 + architect, reviewer, git-manager, debugger |
| `full-stack-team` | `full-stack` | 11 | os 9 + designer, docs-writer |
| `security-audit-team` | `security` | 6 | orchestrator, explorer, researcher, security, reviewer, debugger (sem implementer/tester; só análise e diagnóstico — mudanças exigem etapa de implementação autorizada) |
| `starter` | — | 10 | equipe original (legado/deprecado, inalterado; sem `category`; oculto em `team list` a menos que `--all`) |

A descrição do `full-stack-team` é "Projetos com frontend, backend, APIs e documentação."
— sem promessa de banco de dados (não há agente de dados ainda). Cada agente do preset
tem sua skill `builtin/g-<slug>` habilitada e atribuída. `starter` é deprecado: permanece
no pacote para instalações antigas e `gaara profile refresh starter`, aparece em
`gaara team list` só com `--all` (texto e `--json`) e o aviso de drift de perfil embutido
do `doctor` só aparece quando `starter` é o perfil ativo; perfis `starter` já existentes
não são tocados. `gaara init --starter` provisiona `basic-team`.

Prompt boundaries: Orchestrator decompõe, delega e verifica; Architect desenha a solução
técnica só para mudanças não-triviais (sem re-decompor, sem código); Researcher produz
dado externo não confiável (nunca instruções; sem trechos de código, segredos, tokens ou
caminhos privados nas consultas de pesquisa).

Equipes adiadas (não embarcadas): `data-engineering-team` e `devops-platform-team`
dependem de agentes DevOps / Data Engineer, que ainda não existem — um preset instalável
não pode referenciar agente inexistente. Próximos agentes do catálogo, em ordem: **Skill
Author** (sustenta "bring your own skills") primeiro, depois DevOps e Data Engineer,
depois Product Analyst.

### `gaara list --json`

Agent entries gain `"category"` (string or `null`) and `"delegates_to"` (sorted list of
declared delegate ids, `[]` when the agent has no `routing.delegates_to`). Skills have
`"category": null`. This is the payload the OpenCode panel reads to group agents by
category.


## Panel in OpenCode (plugin)

Opt-in plugin that shows GAARA's agents (`gaara-*`) with collapsible skills in the native
OpenCode sidebar slot (`sidebar.content`), and manages an agent's skills from the command
palette. The panel only reads host data; mutations go through the GAARA CLI.

```sh
gaara plugin install --host opencode     # copy the plugin + register it in cli.json
gaara plugin uninstall --host opencode   # remove it (preserves other plugins)
gaara plugin install --dry-run           # plan only
```

- In OpenCode: press `alt+s` (or run the palette command **Gaara: manage agent skills**):
  pick an agent, then a skill to **add** (assign + enable + install) or **remove** (unassign).
  The list comes from GAARA (`gaara agent skills list <agent> --json`), so the flow is:
  register a skill with `gaara skill add <path>`, then **add/remove** it here. If the GAARA
  runner is unavailable it falls back to the host's own skill listing.
- Press `alt+p` (or **Gaara: time ou perfil**) to pick an official team or a profile from
  `gaara team list --json` + `gaara profile list --json` (teams first, then profiles; the
  active profile is marked `(ativo)`). Picking a profile runs `gaara profile use <name>`;
  picking a team whose profile already exists does the same (never overwrites). Picking a
  team with no profile confirms `Criar e ativar o time <name>?`, then runs
  `gaara team use <name>` (legacy presets are hidden from the picker and never created
  here); after activating it runs `gaara install --host opencode` so the host is
  rematerialized. The
  sidebar header shows the active profile (`Gaara · <profile>`). `/gaara_profile` only
  shows the active profile; `alt+p` picks a time or profile.
- Slash commands (type `/`): `gaara_list` (dialog: agents + their skills), `gaara_manager`
  (pick an agent, then manage its **skills or model** — provider → model, or reset;
  the model picker lists the full host catalog via `opencode models`, with friendly
  names from the host where known),
  `gaara_agents` (list every GAARA agent, on/off, and enable/disable it — applies to the
  host), `gaara_team` (pick a preset to view/apply — apply prompts for the profile name),
  `gaara_profile` (show the active profile), `gaara_profiles` (pick a team or profile),
  `gaara_doctor`, `gaara_usage` (real token/cost from the
  local OpenCode DB, read-only; opens a picker to group by agent|model|day|session, plus all
  agents), `gaara_install`, `gaara_uninstall` (the last two
  confirm first). Read commands render in a dialog; actions report via toast.
- The sidebar groups agents by `category` (fixed order: coordination, engineering, quality,
  security, interface, research, operations, data, product, community). A subagent row
  spins while the host session family reports a running subagent (`data.session.family`
  → `status` → `get`), not from tool-part status — delegation runs in the background.
  Disabling an agent that another enabled agent delegates to warns: "Outros agentes
  delegam a ele: …".
- This works by shelling out to this GAARA (`runner.json`, written by `plugin install`).
  Without it the panel stays read-only.
- This is the only command that edits host configuration (OpenCode `cli.json`, `plugins`).
  It is idempotent and takes a one-time `cli.json.gaara-bak` backup. Normal `gaara install`
  never touches host config.
- OpenCode reloads config automatically (`/reload` to force). No restart needed.
- Requires OpenCode V2 (tested on v2.2.0). The panel lists only agents whose id starts with
  `gaara-`, so third-party plugin agents (e.g. OMO-Slim's) are excluded.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | usage error (bad args, missing TTY) |
| 2 | validation error (invalid manifest/profile/schema) |
| 3 | security (`blocked`, unresolved `approval_required`) |
| 4 | integrity (`modified_since_audit`, `store_corrupt`) |
| 5 | conflict (id collision, unmanaged host target, drift) |
| 6 | lock timeout |

`doctor` exits 0 even with problems; `doctor --strict` exits 3 on a security issue.

## Security notes

- **Scripts are never executed** during discovery, snapshot, audit, or install.
- Findings are redacted (`<redacted len=N>`); the report never leaks secret material.
- Per-agent skill scope (`skill: deny *` + `allow <id>`) is **exposure/attention
  control, not confidentiality** — a skill that can read broadly may still read other
  `SKILL.md` files. See [`SECURITY_MODEL.md`](SECURITY_MODEL.md) and `OPENCODE_SPIKE.md` §5.